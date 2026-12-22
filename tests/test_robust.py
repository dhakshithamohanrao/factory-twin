from __future__ import annotations

from itertools import permutations, product
from pathlib import Path

import pytest

from factory_twin.bench.runner import build_case, run_case
from factory_twin.bench.scenario import load_scenario
from factory_twin.domain import FactoryState
from factory_twin.planners.cpsat import CpSat, SolverSettings, Weights, starting_point
from factory_twin.planners.problem import Problem
from factory_twin.planners.robust import (
    RobustCpSat,
    _solve,
    cvar,
    repair_scenarios,
    total_cost,
)
from factory_twin.planners.rules import WaitForRepair
from factory_twin.planners.validator import validate
from factory_twin.twin.estimates import RepairModel
from factory_twin.twin.whatif import simulate_plan
from test_planners import small_problem

CONFIGS = Path(__file__).parents[1] / "configs"


@pytest.fixture(scope="module")
def failed() -> FactoryState:
    case = build_case(*load_scenario("S7", CONFIGS), seed=3, settings=SolverSettings(seconds=1))
    states: list[FactoryState] = []
    run_case(case, WaitForRepair(), on_replan=lambda state, plan: states.append(state))
    return states[0]


def test_cvar_is_the_average_of_the_worst_share() -> None:
    assert cvar(list(range(1, 21))) == pytest.approx(19.5)  # the worst 2 of 20
    assert cvar([1, 2, 7]) == pytest.approx(7)  # less than one case, so the worst one
    assert cvar(list(range(1, 16))) == pytest.approx((15 + 0.5 * 14) / 1.5)


def test_repair_scenarios_cover_short_and_long(failed: FactoryState) -> None:
    ends = [
        case["M3"] - failed.now for case in repair_scenarios(failed, lambda _: RepairModel(), 7)
    ]
    assert ends == sorted(ends)
    assert ends[0] < 150 and ends[3] == pytest.approx(240) and ends[-1] > 400


def later(problem: Problem, minutes: int) -> Problem:
    copy = Problem(**vars(problem))
    copy.machine_free = {**problem.machine_free, "A": problem.now + minutes}
    return copy


@pytest.mark.parametrize("caution", [0.0, 2.0])
@pytest.mark.parametrize("due", [[30, 40, 50], [20, 20, 20]])
def test_robust_model_equals_brute_force(caution: float, due: list[int]) -> None:
    """One sequence for three repair times, compared with trying every possible plan."""
    base = small_problem([(20, 10), (15, 12), (18, 9)], due, [1, 2, 1])
    problems = [later(base, m) for m in (5, 25, 90)]
    weights = Weights()
    start = starting_point(base, weights)
    found = _solve(problems, start, weights, caution, SolverSettings(seconds=20, workers=4))
    assert found is not None

    tasks = list(base.tasks.values())
    best = float("inf")
    for choice in product(*(sorted(t.minutes) for t in tasks)):
        groups = {m: [t.key for t, c in zip(tasks, choice, strict=True) if c == m] for m in "ABC"}
        for orders in product(*(permutations(g) for g in groups.values())):
            sequences = {m: list(keys) for m, keys in zip(groups, orders, strict=True)}
            try:
                best = min(best, total_cost(problems, sequences, weights, caution))
            except ValueError:
                continue
    assert total_cost(problems, found, weights, caution) == pytest.approx(best, abs=0.02)


def test_robust_plan_is_valid_and_milder_in_bad_cases(failed: FactoryState) -> None:
    fast = SolverSettings(seconds=3)
    robust, basic = RobustCpSat(settings=fast).plan(failed), CpSat(settings=fast).plan(failed)
    assert validate(robust, failed) == []
    assert robust.info["cost"] <= robust.info["cost_of_basic_plan"]
    bad = [simulate_plan(failed, p).average_delay_bad for p in (robust, basic)]
    assert bad[0] <= bad[1] * 1.05
