"""The same order set must mean the same shift, on a busy computer too."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from factory_twin.bench.runner import FIRST_PLAN, Case, build_case
from factory_twin.bench.scenario import load_scenario

CONFIGS = Path(__file__).parents[1] / "configs"


def test_first_plan_and_due_dates_repeat() -> None:
    scenario, factory = load_scenario("S1", CONFIGS)
    assert FIRST_PLAN.work_limit is not None
    settings = FIRST_PLAN.model_copy(update={"work_limit": 1.0})

    def build(_: int) -> Case:
        return build_case(scenario, factory, 1002, settings)

    alone = build(0)
    with ThreadPoolExecutor(3) as pool:
        for other in pool.map(build, range(3)):
            assert other.orders == alone.orders
            assert other.first_plan.assignments == alone.first_plan.assignments
