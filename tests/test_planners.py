"""Every planner makes valid plans, and the optimizer finds the true optimum on small cases."""

from __future__ import annotations

from itertools import permutations, product
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from factory_twin.bench.runner import PLANNERS, Case, build_case, make_planner, run_case
from factory_twin.bench.scenario import load_scenario
from factory_twin.domain import EventType, FactoryState, Machine, MachineStatus, Operation, Order
from factory_twin.planners.cpsat import CpSat, SolverSettings, Weights, cost, optimize
from factory_twin.planners.problem import Problem, build_problem, schedule
from factory_twin.planners.rules import Dispatching, WaitForRepair
from factory_twin.planners.validator import validate
from factory_twin.sim.engine import FactorySim
from factory_twin.sim.randomness import Outage
from factory_twin.twin.state import StateTracker

CONFIGS = Path(__file__).parents[1] / "configs"
FAST = SolverSettings(seconds=0.5, workers=4)

MACHINES = [
    Machine(id="A", capabilities={"x": 1.0}, setup_minutes=1),
    Machine(id="B", capabilities={"x": 1.25, "y": 1.0}),
    Machine(id="C", capabilities={"y": 1.5}),
]


@pytest.fixture(scope="module")
def s1() -> Case:
    return build_case(*load_scenario("S1", CONFIGS), seed=1, settings=FAST)


def small_problem(sizes: list[tuple[int, int]], due: list[int], priority: list[int]) -> Problem:
    """Three orders in progress at minute 10, when machine A has just failed for 30 minutes."""
    orders = [
        Order(
            id=f"O{i}",
            due=due[i],
            priority=priority[i],
            operations=tuple(
                Operation(order_id=f"O{i}", step=n, capability="xy"[n], minutes=minutes)
                for n, minutes in enumerate(size)
            ),
        )
        for i, size in enumerate(sizes)
    ]
    sim = FactorySim(
        MACHINES, orders, outages=[Outage(machine="A", start=10, duration=30, estimate=30)]
    )
    sim.apply_plan(Dispatching("fifo").plan(StateTracker.replay(sim.events).state))
    sim.run_to_next(lambda e: e.type is EventType.MACHINE_DOWN)
    return build_problem(StateTracker.replay(sim.events).state, freeze=0)


def brute_force(problem: Problem, weights: Weights) -> float:
    """The best cost over every machine choice and every sequence."""
    best = float("inf")
    tasks = list(problem.tasks.values())
    for choice in product(*(sorted(t.minutes) for t in tasks)):
        groups = {m: [t.key for t, c in zip(tasks, choice, strict=True) if c == m] for m in "ABC"}
        for orders in product(*(permutations(g) for g in groups.values())):
            sequences = dict(zip(groups, orders, strict=True))
            try:
                slots = schedule(problem, sequences)
            except ValueError:
                continue  # these sequences wait for each other in a circle
            best = min(best, cost(problem, slots, weights))
    return best


@settings(max_examples=25, deadline=None)
@given(
    sizes=st.lists(st.tuples(st.integers(5, 30), st.integers(5, 30)), min_size=3, max_size=3),
    due=st.lists(st.integers(10, 80), min_size=3, max_size=3),
    priority=st.lists(st.integers(1, 3), min_size=3, max_size=3),
    worst=st.sampled_from([0.0, 2.0]),
)
def test_cpsat_equals_brute_force(
    sizes: list[tuple[int, int]], due: list[int], priority: list[int], worst: float
) -> None:
    problem = small_problem(sizes, due, priority)
    weights = Weights(worst=worst)
    sequences, info = optimize(problem, weights, SolverSettings(seconds=20, workers=4))
    assert info["status"] == "OPTIMAL"
    found = cost(problem, schedule(problem, sequences), weights)
    assert found == pytest.approx(brute_force(problem, weights), abs=0.01)


@pytest.mark.parametrize("name", PLANNERS)
def test_every_planner_finishes_s1_with_valid_plans(s1: Case, name: str) -> None:
    run = run_case(s1, make_planner(name, s1, settings=FAST))  # raises if a plan is invalid
    assert len(run.plans) == 2  # at the failure and at the repair
    assert run.kpis.worst_delay >= run.kpis.average_delay


@pytest.mark.parametrize("name", ["S2", "S3", "S4", "S5", "S7", "S8"])
def test_scenarios_run(name: str) -> None:
    case = build_case(*load_scenario(name, CONFIGS), seed=2, settings=FAST)
    waiting = run_case(case, make_planner("wait", case))
    optimized = run_case(case, make_planner("cpsat", case, settings=FAST))
    machines = {e.machine for e in optimized.events if e.type is EventType.STEP_FINISHED}
    if name == "S5":
        assert len(waiting.plans) > 2  # also replans when the repair is overdue
    if name == "S8":
        assert "M7" in machines
    if name == "S4":
        assert "R01" in {e.order for e in optimized.events if e.type is EventType.ORDER_FINISHED}


def state_at_failure(case: Case) -> FactoryState:
    states: list[FactoryState] = []
    run_case(case, WaitForRepair(), on_replan=lambda state, plan: states.append(state))
    return states[0]


def test_steps_about_to_start_are_frozen(s1: Case) -> None:
    state = state_at_failure(s1)
    assert state.machines["M3"].status is MachineStatus.DOWN
    problem = build_problem(state)
    plan = CpSat(settings=FAST).plan(state)
    assert problem.frozen
    assert plan.machine_of().items() >= {k: s.machine for k, s in problem.frozen.items()}.items()
    assert all(s.machine != "M3" for s in problem.frozen.values())


def test_the_optimizer_is_never_worse_than_its_starting_point(s1: Case) -> None:
    problem = build_problem(state_at_failure(s1))
    for rule in ("wait", "edd"):
        planner = WaitForRepair() if rule == "wait" else Dispatching(rule)
        plan = planner.plan(state_at_failure(s1))
        other = {m: [k for k in keys if k in problem.tasks] for m, keys in plan.sequences().items()}
        best, _ = optimize(problem, Weights(), FAST)
        assert (
            cost(problem, schedule(problem, best), Weights())
            <= cost(problem, schedule(problem, other), Weights()) + 0.01
        )


def test_the_validator_finds_each_kind_of_mistake(s1: Case) -> None:
    state = state_at_failure(s1)
    good = WaitForRepair().plan(state)
    assert validate(good, state) == []
    items = list(good.assignments)
    on_m3 = next(i for i, a in enumerate(items) if a.machine == "M3")
    second = next(i for i, a in enumerate(items) if a.step == 3)

    def changed(index: int, **update: object) -> str:
        new = [*items]
        new[index] = new[index].model_copy(update=update)
        return " / ".join(validate(good.model_copy(update={"assignments": tuple(new)}), state))

    assert "missing" in " ".join(
        validate(good.model_copy(update={"assignments": tuple(items[1:])}), state)
    )
    assert "twice" in " ".join(
        validate(good.model_copy(update={"assignments": (*items, items[0])}), state)
    )
    assert "being repaired" in changed(on_m3, start=state.now, end=state.now + 500)
    assert "too little time" in changed(on_m3, end=items[on_m3].start + 1)
    assert "cannot do" in changed(on_m3, machine="M6")
    assert "unknown machine" in changed(on_m3, machine="M99")
    assert "too early" in changed(second, start=0, end=500)
    assert "before" in changed(second, start=state.now, end=state.now + 100)
    assert "overlap" in changed(on_m3, end=items[on_m3].end + 400)
    assert "not waiting" in changed(0, order_id="nobody")
