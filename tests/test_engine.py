"""Evidence that the simulator is right: theory, conservation, no overlaps, repeatability."""

from __future__ import annotations

from itertools import pairwise

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from conftest import queue_plan
from factory_twin.config import FactoryConfig, draw_orders
from factory_twin.domain import (
    Event,
    EventType,
    Machine,
    MachineStatus,
    Operation,
    Order,
    StepStatus,
)
from factory_twin.sim.engine import FactorySim, PlanRejected
from factory_twin.sim.kpis import calculate_kpis, order_finish_times, work_periods
from factory_twin.sim.log import dump_events, read_log, write_log
from factory_twin.sim.randomness import Outage, draw_outages
from factory_twin.twin.state import StateTracker

M1 = Machine(id="M1", capabilities={"cut": 1.0})


def one_step(order_id: str, minutes: float, release: float = 0, due: float = 0) -> Order:
    op = Operation(order_id=order_id, step=0, capability="cut", minutes=minutes)
    return Order(id=order_id, release=release, due=due, operations=(op,))


@pytest.mark.slow
@pytest.mark.parametrize("load", [0.5, 0.7])
def test_mm1_wait_is_within_5_percent_of_theory(load: float) -> None:
    n = 120_000
    rng = np.random.default_rng(1)
    arrivals = np.cumsum(rng.exponential(1 / load, n))
    services = rng.exponential(1, n)
    orders = [
        one_step(f"J{i}", s, a) for i, (a, s) in enumerate(zip(arrivals, services, strict=True))
    ]
    sim = FactorySim([M1], orders)
    sim.apply_plan(queue_plan(orders, [M1]))
    sim.run()
    starts = np.array([e.time for e in sim.events if e.type is EventType.SETUP_STARTED])
    wait = float(np.mean(starts - arrivals))
    theory = load / (1 - load)  # mean time in the queue when the mean service time is 1
    assert wait == pytest.approx(theory, rel=0.05)


def run_random(
    factory: FactoryConfig, seed: int, choice: int, resume: bool
) -> tuple[FactorySim, list[Order]]:
    orders = draw_orders(factory.orders, seed)
    # Failures far more often than in the reference factory, to stress the engine.
    models = {
        m: f.model_copy(update={"mean_time_to_failure": 200.0, "median_repair": 40.0})
        for m, f in factory.failures.items()
    }
    sim = FactorySim(
        factory.machines,
        orders,
        seed=seed,
        outages=draw_outages(seed, models, 5000),
        processing_variation=0.1,
        resume_interrupted=resume,
    )
    sim.apply_plan(queue_plan(orders, list(factory.machines), choice))
    return sim, orders


@settings(max_examples=40, deadline=None)
@given(seed=st.integers(0, 10**6), choice=st.integers(0, 5), resume=st.booleans())
def test_invariants(reference: FactoryConfig, seed: int, choice: int, resume: bool) -> None:
    sim, orders = run_random(reference, seed, choice, resume)

    # Conservation at any moment: orders in = finished + still in the shop.
    sim.run_until(300)
    released = {e.order for e in sim.events if e.type is EventType.ORDER_RELEASED}
    finished = set(order_finish_times(sim.events))
    in_shop = {
        o.id
        for o in orders
        if o.id in released
        and any(sim.step_status[op.key] is not StepStatus.DONE for op in o.operations)
    }
    assert finished | in_shop == released
    assert not finished & in_shop

    sim.run()
    assert set(order_finish_times(sim.events)) == {o.id for o in orders}

    # No machine does two things at once, and none works while it is down.
    periods = work_periods(sim.events)
    for machine in reference.machines:
        mine = [p for p in periods if p.machine == machine.id]
        for before, after in pairwise(mine):
            assert before.end <= after.start + 1e-9

    # Each step finishes exactly once, and only after the step before it.
    done = [p for p in periods if p.order and p.outcome == "done"]
    times = {(p.order, p.step): p for p in done}
    assert len(times) == len(done) == sum(len(o.operations) for o in orders)
    for order in orders:
        assert times[order.id, 0].start >= order.release
        for op in order.operations[1:]:
            assert times[order.id, op.step].start >= times[order.id, op.step - 1].end - 1e-9


@settings(max_examples=20, deadline=None)
@given(seed=st.integers(0, 10**6), stop=st.floats(0, 900))
def test_twin_reaches_the_factory_state(reference: FactoryConfig, seed: int, stop: float) -> None:
    sim, _ = run_random(reference, seed, 0, False)
    sim.run_until(stop)
    state = StateTracker.replay(sim.events).state
    assert {m: s.status for m, s in state.machines.items()} == sim.machine_status
    assert {k: s.status for k, s in state.steps.items()} == sim.step_status


def test_same_seed_gives_an_identical_log(reference: FactoryConfig, tmp_path) -> None:
    logs = []
    for _ in range(2):
        sim, _orders = run_random(reference, 7, 1, False)
        sim.run()
        logs.append(dump_events(sim.events))
    assert logs[0] == logs[1]
    write_log(sim.events, tmp_path / "log.jsonl")
    assert read_log(tmp_path / "log.jsonl") == sim.events


@pytest.mark.parametrize(("resume", "finish"), [(False, 80), (True, 70)])
def test_interrupted_step_restarts_or_resumes(resume: bool, finish: float) -> None:
    order = one_step("A", 50, due=60)
    outage = Outage(machine="M1", start=10, duration=20, estimate=5)
    sim = FactorySim([M1], [order], outages=[outage], resume_interrupted=resume)
    sim.apply_plan(queue_plan([order], [M1]))
    sim.run()
    assert order_finish_times(sim.events) == {"A": finish}
    kpis = calculate_kpis(sim.events, [order])
    assert kpis.average_delay == kpis.worst_delay == finish - 60
    assert kpis.on_time_share == 0


def test_the_true_repair_time_is_not_in_the_events() -> None:
    order = one_step("A", 50)
    outage = Outage(machine="M1", start=10, duration=123.5, estimate=60)
    sim = FactorySim([M1], [order], outages=[outage])
    sim.apply_plan(queue_plan([order], [M1]))
    sim.run_until(20)
    down = next(e for e in sim.events if e.type is EventType.MACHINE_DOWN)
    assert down.details == {"estimate": 60}


def test_failure_at_time_zero_and_directly_after_a_repair() -> None:
    order = one_step("A", 5)
    outages = [
        Outage(machine="M1", start=0, duration=10, estimate=10),
        Outage(machine="M1", start=10, duration=10, estimate=10),
        Outage(machine="M1", start=15, duration=99, estimate=10),  # still down, so skipped
    ]
    sim = FactorySim([M1], [order], outages=outages)
    sim.apply_plan(queue_plan([order], [M1]))
    sim.run()
    assert order_finish_times(sim.events) == {"A": 25}
    assert sim.machine_status["M1"] is MachineStatus.IDLE


def test_replanning_while_a_step_is_interrupted() -> None:
    """The step that was cut off can move to another machine at the moment of the failure."""
    m2 = Machine(id="M2", capabilities={"cut": 1.0})
    order = one_step("A", 50)
    sim = FactorySim(
        [M1, m2], [order], outages=[Outage(machine="M1", start=10, duration=500, estimate=5)]
    )
    sim.apply_plan(queue_plan([order], [M1]))
    event: Event | None = sim.run_to_next(lambda e: e.type is EventType.MACHINE_DOWN)
    assert event is not None and event.time == 10
    sim.apply_plan(queue_plan([order], [m2]))
    sim.run()
    assert order_finish_times(sim.events) == {"A": 60}


def test_bad_plans_are_refused() -> None:
    a, b = one_step("A", 5), one_step("B", 5)
    mill = Machine(id="M9", capabilities={"mill": 1.0})
    sim = FactorySim([M1, mill], [a, b])
    with pytest.raises(PlanRejected, match="misses"):
        sim.apply_plan(queue_plan([a], [M1]))
    with pytest.raises(PlanRejected, match="repeated"):
        sim.apply_plan(queue_plan([a, a, b], [M1]))
    good = queue_plan([a, b], [M1])
    wrong = good.model_copy(
        update={
            "assignments": tuple(x.model_copy(update={"machine": "M9"}) for x in good.assignments)
        }
    )
    with pytest.raises(PlanRejected, match="cannot"):
        sim.apply_plan(wrong)
