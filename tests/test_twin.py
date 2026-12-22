from __future__ import annotations

import random
import time
from pathlib import Path

import numpy as np
import pytest

from factory_twin.bench.runner import build_case, run_case
from factory_twin.bench.scenario import load_scenario
from factory_twin.config import FactoryConfig, draw_orders
from factory_twin.domain import Event, EventType, FactoryState, MachineStatus
from factory_twin.planners.cpsat import SolverSettings
from factory_twin.planners.rules import Dispatching, WaitForRepair
from factory_twin.sim.engine import FactorySim
from factory_twin.sim.randomness import draw_outages
from factory_twin.twin.estimates import FailureHistory, RepairModel
from factory_twin.twin.state import StateTracker
from factory_twin.twin.sync import EventSync
from factory_twin.twin.whatif import simulate_plan

CONFIGS = Path(__file__).parents[1] / "configs"


def long_run(factory: FactoryConfig, orders: int) -> FactorySim:
    book = draw_orders(factory.orders.model_copy(update={"count": orders}), 3)
    sim = FactorySim(
        factory.machines, book, seed=3, outages=draw_outages(3, factory.failures, 20_000)
    )
    sim.apply_plan(Dispatching("fifo").plan(StateTracker.replay(sim.events).state))
    sim.run()
    return sim


def test_twin_equals_factory_after_bad_messages(reference: FactoryConfig) -> None:
    """The gate of phase 3: over 1,000 events, 5% twice, many out of order, some lost."""
    sim = long_run(reference, 85)
    events = sim.events
    assert len(events) > 1000
    rng = random.Random(1)
    messages: list[tuple[float, Event]] = []
    for i, event in enumerate(events):
        if rng.random() > 0.03:  # 3% are lost
            messages.append((i + rng.uniform(0, 8), event))
        if rng.random() < 0.05:  # 5% come a second time
            messages.append((i + rng.uniform(0, 30), event))
    messages.sort(key=lambda m: m[0])

    order: list[int] = []
    sync = EventSync(on_applied=lambda e: order.append(e.id))
    for _, event in messages:
        sync.receive(event)
    sync.expect(len(events))
    assert not sync.in_sync
    assert sync.duplicates > 0
    while (gap := sync.missing) is not None:
        for event in events[gap[0] - 1 : gap[1]]:
            sync.receive(event)

    assert order == list(range(1, len(events) + 1))
    assert sync.tracker.state == StateTracker.replay(events).state
    state = sync.tracker.state
    assert {k: s.status for k, s in state.steps.items()} == sim.step_status
    assert {m: s.status for m, s in state.machines.items()} == sim.machine_status


def test_a_lost_last_message_is_noticed() -> None:
    sync = EventSync()
    assert sync.in_sync
    sync.expect(2)
    assert sync.missing == (1, 2)


def failure(machine: str, start: float, took: float, announced: float, number: int) -> list[Event]:
    down = Event(id=number, time=start, type=EventType.MACHINE_DOWN, machine=machine,
                 details={"estimate": announced})  # fmt: skip
    up = Event(id=number + 1, time=start + took, type=EventType.MACHINE_UP, machine=machine)
    return [down, up]


def test_repair_model_learns_from_events() -> None:
    rng = np.random.default_rng(0)
    events = []
    for i in range(200):
        took = 60 * float(np.exp(rng.normal(0.5, 0.2)))  # repairs take longer than announced
        events += failure("M3", i * 1000, took, 60, 2 * i + 1)
    history = FailureHistory(events)
    model = history.repair_model("M3")
    assert model.log_mean == pytest.approx(0.5, abs=0.05)
    assert model.log_sigma == pytest.approx(0.2, abs=0.05)
    assert history.repair_model("M1") == RepairModel()  # nothing known, so the default
    assert history.mean_time_to_failure("M1") is None


def test_a_repair_cannot_be_shorter_than_the_time_so_far() -> None:
    model = RepairModel()
    assert model.quantile(240, 0.5) == pytest.approx(240)
    assert model.quantile(240, 0.5, elapsed=300) > 300
    draws = model.draw(240, np.random.default_rng(0), 500, elapsed=300)
    assert draws.min() >= 301


@pytest.fixture(scope="module")
def failed() -> FactoryState:
    case = build_case(*load_scenario("S1", CONFIGS), seed=4, settings=SolverSettings(seconds=0.5))
    states: list[FactoryState] = []
    run_case(case, WaitForRepair(), on_replan=lambda state, plan: states.append(state))
    return states[0]


def test_what_if_continues_from_the_snapshot(failed: FactoryState) -> None:
    """Without randomness, the simulation ends exactly when the plan says."""
    plan = Dispatching("edd").plan(failed)
    sim = FactorySim.from_state(failed, up_at={"M3": 360.0})
    assert sim.machine_status["M3"] is MachineStatus.DOWN
    sim.apply_plan(plan)
    sim.run()
    actual = {
        f"{e.order}/{e.step}": e.time for e in sim.events if e.type is EventType.STEP_FINISHED
    }
    for a in plan.assignments:
        assert actual[a.key] <= a.end + 1e-6  # plans round up to whole minutes
        assert actual[a.key] >= a.end - 25


def test_forecast_is_repeatable_fast_and_shows_the_risk(failed: FactoryState) -> None:
    waiting, rule = WaitForRepair().plan(failed), Dispatching("edd").plan(failed)
    begin = time.perf_counter()
    first = simulate_plan(failed, waiting)
    assert time.perf_counter() - begin < 15
    assert first == simulate_plan(failed, waiting)
    assert first.average_delay_bad > first.average_delay
    assert first.average_delay > simulate_plan(failed, rule).average_delay
