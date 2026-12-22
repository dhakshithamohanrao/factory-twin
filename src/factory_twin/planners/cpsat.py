"""The optimizer: searches all machine choices and sequences with Google's CP-SAT solver."""

from __future__ import annotations

from collections.abc import Mapping
from itertools import pairwise
from typing import Any

from ortools.sat.python import cp_model
from pydantic import Field

from factory_twin.domain.models import FactoryState, Frozen, Plan
from factory_twin.planners.problem import (
    Problem,
    Restrict,
    Sequences,
    Slot,
    build_problem,
    make_plan,
    schedule,
    tardiness,
)
from factory_twin.planners.rules import RULES, dispatch, keep_old_sequences

SCALE = 100  # CP-SAT works with whole numbers, so weights are rounded to 1/100.


class Weights(Frozen):
    """What one unit of each goal costs, compared with one minute of lateness."""

    lateness: float = Field(default=1.0, ge=0)
    """Per minute late, multiplied by the priority of the order."""
    makespan: float = Field(default=0.05, ge=0)
    """Per minute until the last order is finished."""
    moved_step: float = Field(default=2.0, ge=0)
    """Per step that goes to another machine than before."""
    worst: float = Field(default=0.0, ge=0)
    """Per minute that the latest order is late."""


class SolverSettings(Frozen):
    seconds: float = Field(default=4.0, gt=0)
    work_limit: float | None = None
    """Limit in the solver's own unit of work. It makes runs repeatable on any computer."""
    workers: int = Field(default=8, gt=0)
    seed: int = 1


def cost(problem: Problem, slots: Mapping[str, Slot], weights: Weights) -> float:
    """The value the optimizer minimizes, calculated without the solver."""
    late = tardiness(problem, slots)
    old = problem.old_machine
    end = max([*problem.machine_free.values(), *(s.end for s in slots.values())])
    return (
        weights.lateness * sum(problem.orders[o].priority * t for o, t in late.items())
        + weights.makespan * end
        + weights.moved_step * sum(old.get(k, s.machine) != s.machine for k, s in slots.items())
        + weights.worst * max(late.values(), default=0.0)
    )


class CpSat:
    """Replans everything that has not started, and trusts the announced repair time."""

    def __init__(
        self,
        weights: Weights | None = None,
        settings: SolverSettings | None = None,
        name: str = "cpsat",
        restrict: Restrict | None = None,
    ) -> None:
        self.name = name
        self.restrict = restrict
        self.weights = weights or Weights()
        self.settings = settings or SolverSettings()

    def plan(self, state: FactoryState) -> Plan:
        problem = build_problem(state, restrict=self.restrict)
        sequences, info = optimize(problem, self.weights, self.settings)
        return make_plan(problem, sequences, self.name, **info)


def starting_point(problem: Problem, weights: Weights) -> Sequences:
    """The better of the old plan and a simple rule. The optimizer can only improve on it."""
    options = [dispatch(problem, RULES["edd"])]
    old = problem.old_machine
    if all(old.get(t.key, m) in t.minutes for t in problem.tasks.values() for m in t.minutes):
        options.insert(0, keep_old_sequences(problem))  # still allowed by the wishes
    return min(options, key=lambda s: cost(problem, schedule(problem, s), weights))


def optimize(
    problem: Problem, weights: Weights, settings: SolverSettings
) -> tuple[Sequences, dict[str, Any]]:
    start_sequences = starting_point(problem, weights)
    if not problem.tasks:
        return start_sequences, {"status": "OPTIMAL", "cost": 0.0, "bound": 0.0}
    hint = schedule(problem, start_sequences)

    model = cp_model.CpModel()
    horizon = max([*problem.machine_free.values(), *problem.order_ready.values()]) + sum(
        max(t.minutes.values()) for t in problem.tasks.values()
    )
    on_machine: dict[str, list[cp_model.IntervalVar]] = {m: [] for m in problem.machine_free}
    starts: dict[str, cp_model.IntVar] = {}
    ends: dict[str, cp_model.IntVar] = {}
    chosen: dict[tuple[str, str], cp_model.IntVar] = {}
    moved: list[cp_model.IntVar] = []
    old = problem.old_machine

    for task in problem.tasks.values():
        key = task.key
        start = starts[key] = model.new_int_var(
            problem.order_ready[task.order], horizon, f"s {key}"
        )
        end = ends[key] = model.new_int_var(0, horizon, f"e {key}")
        model.add_hint(start, hint[key].start)
        model.add_hint(end, hint[key].end)
        for machine, minutes in task.minutes.items():
            use = chosen[key, machine] = model.new_bool_var(f"{key} on {machine}")
            on_machine[machine].append(
                model.new_optional_interval_var(start, minutes, end, use, f"{key} {machine}")
            )
            model.add(start >= problem.machine_free[machine]).only_enforce_if(use)
            model.add_hint(use, hint[key].machine == machine)
            if key in old and machine != old[key]:
                moved.append(use)
        model.add_exactly_one(chosen[key, m] for m in task.minutes)

    for intervals in on_machine.values():
        model.add_no_overlap(intervals)
    for machine in problem.fixed:
        for first, second in pairwise(problem.old_sequences[machine]):
            model.add(starts[second] >= ends[first])

    late: dict[str, cp_model.IntVar] = {}
    already_late = tardiness(problem, hint)
    makespan = model.new_int_var(0, horizon, "makespan")
    for order, tasks in problem.tasks_by_order().items():
        for before, after in pairwise(tasks):
            model.add(starts[after.key] >= ends[before.key])
        last = ends[tasks[-1].key]
        due = int(problem.orders[order].due)
        late[order] = model.new_int_var(0, max(horizon - due, 0), f"late {order}")
        model.add(late[order] >= last - due)
        model.add(makespan >= last)

    def scaled(weight: float) -> int:
        return round(weight * SCALE)

    objective: list[Any] = [
        scaled(weights.lateness * problem.orders[o].priority) * t for o, t in late.items()
    ]
    objective += [scaled(weights.makespan) * makespan]
    objective += [scaled(weights.moved_step) * use for use in moved]
    if weights.worst:
        settled = max((int(t) for o, t in already_late.items() if o not in late), default=0)
        worst = model.new_int_var(settled, max(horizon, settled), "worst")
        for t in late.values():
            model.add(worst >= t)
        objective.append(scaled(weights.worst) * worst)
    model.minimize(sum(objective))

    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = settings.seconds
    solver.parameters.num_workers = settings.workers
    solver.parameters.random_seed = settings.seed
    if settings.work_limit is not None:
        solver.parameters.max_deterministic_time = settings.work_limit
        solver.parameters.interleave_search = settings.workers > 1
    status = solver.solve(model)
    info: dict[str, Any] = {"status": solver.status_name(status), "weights": weights.model_dump()}
    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return start_sequences, info

    sequences: Sequences = {m: [] for m in problem.machine_free}
    for key in sorted(problem.tasks, key=lambda k: solver.value(starts[k])):
        machine = next(m for m in problem.tasks[key].minutes if solver.value(chosen[key, m]))
        sequences[machine].append(key)
    info["cost"] = solver.objective_value / SCALE
    info["bound"] = solver.best_objective_bound / SCALE
    return sequences, info


class Oracle:
    """CP-SAT that knows the future: true repair and processing times.

    Nobody can plan like this. It shows how much better a real planner could still get.
    """

    name = "oracle"

    def __init__(
        self,
        up_at: Mapping[str, float],
        factors: Mapping[str, float],
        weights: Weights | None = None,
        settings: SolverSettings | None = None,
    ) -> None:
        self.up_at, self.factors = up_at, factors
        self.weights = weights or Weights()
        self.settings = settings or SolverSettings()

    def plan(self, state: FactoryState) -> Plan:
        truth = build_problem(state, up_at=self.up_at, factors=self.factors)
        fixed = sorted(truth.frozen.items(), key=lambda item: item[1].start)
        sequences, info = optimize(truth, self.weights, self.settings)
        # Give the times a normal planner would state, so nothing secret is in the plan.
        public = build_problem(state, freeze=0)
        full = {m: [k for k, s in fixed if s.machine == m] + keys for m, keys in sequences.items()}
        return make_plan(public, full, self.name, **info)
