"""The robust optimizer: one plan that works across many possible repair times.

The machine and the sequence of each step are decided once, because the shop floor needs one
plan. The start times may differ for each repair time.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Sequence
from itertools import combinations, pairwise
from typing import Any

from ortools.sat.python import cp_model

from factory_twin.domain.models import FactoryState, MachineStatus, Plan
from factory_twin.planners.cpsat import SCALE, SolverSettings, Weights, optimize, starting_point
from factory_twin.planners.problem import (
    Problem,
    Restrict,
    Sequences,
    build_problem,
    make_plan,
    schedule,
)
from factory_twin.planners.problem import tardiness as lateness
from factory_twin.twin.estimates import RepairModel

TAIL = 0.1
Models = Callable[[str], RepairModel]


def repair_scenarios(state: FactoryState, models: Models, count: int) -> list[dict[str, float]]:
    """Equally likely repair times from short to very long, for all broken machines."""
    down = [m for m, s in state.machines.items() if s.status is MachineStatus.DOWN]
    result: list[dict[str, float]] = [{} for _ in range(count if down else 1)]
    for n, machine_id in enumerate(down):
        machine = state.machines[machine_id]
        since, announced = machine.down_since or 0.0, machine.repair_estimate or 60.0
        model = models(machine_id)
        for i in range(count):
            # Shift the order for each further machine, so that long repairs do not coincide.
            level = ((i * (2 * n + 1) + n) % count + 0.5) / count
            total = model.quantile(announced, level, state.now - since)
            result[i][machine_id] = since + total
    return result


def total_cost(
    problems: Sequence[Problem], sequences: Sequences, weights: Weights, caution: float
) -> float:
    """Average cost over the repair times, plus the weighted average of the worst 10%."""
    late, ends = [], []
    for problem in problems:
        slots = schedule(problem, sequences)
        late.append(
            sum(problem.orders[o].priority * t for o, t in lateness(problem, slots).items())
        )
        ends.append(max([*problem.machine_free.values(), *(s.end for s in slots.values())]))
    old = problems[0].old_machine
    moved = sum(old.get(k, m) != m for m, keys in sequences.items() for k in keys)
    n = len(problems)
    return (
        weights.lateness * (sum(late) / n + caution * cvar(late))
        + weights.makespan * sum(ends) / n
        + weights.moved_step * moved
    )


def cvar(values: Sequence[float], tail: float = TAIL) -> float:
    """Average of the worst share of equally likely values."""
    left, total = tail * len(values), 0.0
    for value in sorted(values, reverse=True):
        part = min(1.0, left)
        total += part * value
        left -= part
        if left <= 0:
            break
    return total / (tail * len(values))


class RobustCpSat:
    def __init__(
        self,
        models: Models | None = None,
        *,
        scenarios: int = 7,
        caution: float = 0.5,
        weights: Weights | None = None,
        first: SolverSettings | None = None,
        settings: SolverSettings | None = None,
        name: str = "robust",
        restrict: Restrict | None = None,
    ) -> None:
        self.restrict = restrict
        self.name = name
        self.models = models or (lambda _: RepairModel())
        self.scenarios = scenarios
        self.caution = caution
        self.weights = weights or Weights()
        self.first = first or settings or SolverSettings(seconds=3)
        self.settings = settings or SolverSettings(seconds=8)

    def plan(self, state: FactoryState) -> Plan:
        begin = time.perf_counter()
        nominal = build_problem(state, restrict=self.restrict)
        basic, info = optimize(nominal, self.weights, self.first)
        cases = repair_scenarios(state, self.models, self.scenarios)
        if len(cases) == 1:  # no machine is down, so there is nothing to protect against
            return make_plan(nominal, basic, self.name, **info)
        problems = [build_problem(state, up_at=case, restrict=self.restrict) for case in cases]
        if any(p.tasks.keys() != nominal.tasks.keys() for p in problems):
            raise RuntimeError("the frozen steps must not depend on the repair time")

        candidates = [basic, starting_point(nominal, self.weights)]
        candidates += [starting_point(p, self.weights) for p in problems[-1:]]

        def value(sequences: Sequences) -> float:
            return total_cost(problems, sequences, self.weights, self.caution)

        start = min(candidates, key=value)
        found = _solve(problems, start, self.weights, self.caution, self.settings)
        best = min([start, *([found] if found else [])], key=value)
        return make_plan(
            nominal,
            best,
            self.name,
            repair_minutes=[round(max(c.values()) - state.now) for c in cases],
            cost=value(best),
            cost_of_basic_plan=value(basic),
            seconds=round(time.perf_counter() - begin, 2),
        )


def _solve(
    problems: Sequence[Problem],
    start: Sequences,
    weights: Weights,
    caution: float,
    settings: SolverSettings,
) -> Sequences | None:
    model = cp_model.CpModel()
    tasks = problems[0].tasks
    old = problems[0].old_machine
    position = {k: (m, i) for m, keys in start.items() for i, k in enumerate(keys)}
    use: dict[tuple[str, str], cp_model.IntVar] = {}
    for task in tasks.values():
        for machine in task.minutes:
            use[task.key, machine] = literal = model.new_bool_var(f"{task.key} on {machine}")
            model.add_hint(literal, position[task.key][0] == machine)
        model.add_exactly_one(use[task.key, m] for m in task.minutes)

    # One decision per pair and machine: which of the two comes first, for every repair time.
    before: list[tuple[str, str, str, cp_model.IntVar]] = []
    for machine in problems[0].machine_free:
        able = [t for t in tasks.values() if machine in t.minutes]
        for a, b in combinations(able, 2):
            both = [use[a.key, machine], use[b.key, machine]]
            if a.order == b.order:  # the steps of one order have a fixed sequence
                first = both[0] if a.step < b.step else both[1]
                pair = (a, b) if a.step < b.step else (b, a)
                before.append((pair[0].key, pair[1].key, machine, first))
                continue
            ab, ba = model.new_bool_var(""), model.new_bool_var("")
            model.add_bool_or([ab, ba, both[0].negated(), both[1].negated()])
            for literal in both:
                model.add_implication(ab, literal)
                model.add_implication(ba, literal)
            model.add_at_most_one([ab, ba])
            (ma, ia), (mb, ib) = position[a.key], position[b.key]
            model.add_hint(ab, ma == mb == machine and ia < ib)
            model.add_hint(ba, ma == mb == machine and ib < ia)
            before += [(a.key, b.key, machine, ab), (b.key, a.key, machine, ba)]

    totals: list[Any] = []
    makespans: list[cp_model.IntVar] = []
    for problem in problems:
        hint = schedule(problem, start)
        horizon = max([*problem.machine_free.values(), *problem.order_ready.values()]) + sum(
            max(t.minutes.values()) for t in tasks.values()
        )
        starts, ends = {}, {}
        rows: dict[str, list[cp_model.IntervalVar]] = {m: [] for m in problem.machine_free}
        for task in problem.tasks.values():
            key = task.key
            starts[key] = model.new_int_var(problem.order_ready[task.order], horizon, "")
            ends[key] = model.new_int_var(0, horizon, "")
            model.add_hint(starts[key], hint[key].start)
            model.add_hint(ends[key], hint[key].end)
            for machine, minutes in task.minutes.items():
                literal = use[key, machine]
                rows[machine].append(
                    model.new_optional_interval_var(starts[key], minutes, ends[key], literal, "")
                )
                model.add(starts[key] >= problem.machine_free[machine]).only_enforce_if(literal)
        for intervals in rows.values():
            model.add_no_overlap(intervals)
        for a_key, b_key, _, literal in before:
            if tasks[a_key].order == tasks[b_key].order:
                continue  # follows from the sequence inside the order
            model.add(starts[b_key] >= ends[a_key]).only_enforce_if(literal)
        for machine in problem.fixed:
            for first_key, second_key in pairwise(problem.old_sequences[machine]):
                model.add(starts[second_key] >= ends[first_key])
        makespan = model.new_int_var(0, horizon, "")
        late = []
        for order, items in problem.tasks_by_order().items():
            for x, y in pairwise(items):
                model.add(starts[y.key] >= ends[x.key])
            due = int(problem.orders[order].due)
            t = model.new_int_var(0, max(horizon - due, 0), "")
            model.add(t >= ends[items[-1].key] - due)
            model.add(makespan >= ends[items[-1].key])
            late.append(problem.orders[order].priority * t)
        total = model.new_int_var(0, 10_000_000, "")
        model.add(total == sum(late))
        totals.append(total)
        makespans.append(makespan)

    n = len(problems)
    # Worst 10% on average = threshold + excess / (10% of the cases).
    # The whole sum is multiplied by n, because the solver needs whole numbers.
    threshold = model.new_int_var(0, 10_000_000, "")
    excess = [model.new_int_var(0, 10_000_000, "") for _ in totals]
    for over, total in zip(excess, totals, strict=True):
        model.add(over >= total - threshold)

    def scaled(value: float) -> int:
        return round(value * SCALE)

    model.minimize(
        scaled(weights.lateness) * sum(totals)
        + scaled(weights.lateness * caution * n) * threshold
        + scaled(weights.lateness * caution / TAIL) * sum(excess)
        + scaled(weights.makespan) * sum(makespans)
        + scaled(weights.moved_step * n)
        * sum(literal for (key, m), literal in use.items() if key in old and old[key] != m)
    )
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = settings.seconds
    solver.parameters.num_workers = settings.workers
    solver.parameters.random_seed = settings.seed
    if solver.solve(model) not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return None
    sequences: Sequences = {m: [] for m in problems[0].machine_free}
    chosen = {k: next(m for m in tasks[k].minutes if solver.value(use[k, m])) for k in tasks}
    # The number of steps that come before a step on its machine gives its place.
    rank = dict.fromkeys(tasks, 0)
    for a_key, b_key, machine, literal in before:
        if chosen[a_key] == chosen[b_key] == machine and solver.value(literal):
            rank[b_key] += 1
    for key in sorted(tasks, key=lambda k: rank[k]):
        sequences[chosen[key]].append(key)
    return sequences
