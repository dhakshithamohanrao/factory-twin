"""The closed loop: the factory fails, the twin proposes, a person approves, the factory follows."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from factory_twin.api.app import create_app
from factory_twin.bus import COMMANDS, EVENTS, MemoryBus, Message
from factory_twin.config import FactoryConfig
from factory_twin.domain import EventType, MachineStatus
from factory_twin.emulator.service import Emulator
from factory_twin.planners.cpsat import SolverSettings
from factory_twin.twin.service import NotPossible, TwinService
from factory_twin.twin.store import Store

PASSPORTS = Path(__file__).parents[1] / "passports" / "reference"
FAST = SolverSettings(seconds=0.5, workers=4)


class LossyBus(MemoryBus):
    """Sends every 20th event twice, and loses every 15th one the first time."""

    def __init__(self) -> None:
        super().__init__()
        self.count = 0
        self.commands: list[Message] = []

    def publish(self, topic: str, message: Message) -> None:
        if topic == COMMANDS:
            self.commands.append(message)
        if topic == EVENTS:
            self.count += 1
            if self.count % 15 == 0:
                return
            if self.count % 20 == 0:
                super().publish(topic, message)
        super().publish(topic, message)


def start(factory: FactoryConfig, bus: MemoryBus) -> tuple[Emulator, TwinService]:
    twin = TwinService(bus, Store(), settings=FAST, runs=10, passports=PASSPORTS)
    return Emulator(factory, bus, settings=FAST), twin


def catch_up(emulator: Emulator, twin: TwinService) -> None:
    for _ in range(50):
        twin._gap_since = None  # do not wait for the pause between two requests
        emulator.heartbeat()
        emulator.advance(0)
        if twin._sync.in_sync:
            return
    raise AssertionError("the twin did not catch up")


def test_closed_loop_over_a_bad_connection(reference: FactoryConfig) -> None:
    bus = LossyBus()
    emulator, twin = start(reference, bus)
    client = TestClient(create_app(twin))
    catch_up(emulator, twin)
    emulator.advance(120)
    catch_up(emulator, twin)
    assert twin.make_proposal() is None  # nothing has gone wrong

    assert client.post("/api/machines/M3/break", json={"estimate": 240}).status_code == 200
    assert client.post("/api/machines/M99/break", json={}).status_code == 409
    emulator.advance(1)
    catch_up(emulator, twin)
    assert emulator.sim.machine_status["M3"] is MachineStatus.DOWN
    proposal = twin.make_proposal()
    assert proposal is not None and proposal.reason == "M3 failed"
    assert {o.planner for o in proposal.options} == {
        "wait",
        "edd",
        "cpsat",
        "cpsat-worst",
        "robust",
    }

    passport = client.get("/api/machines/M3/passport").json()
    live = next(m for m in passport["submodels"] if m["idShort"] == "LiveStatus")
    assert live["submodelElements"][0]["value"] == "down"
    assert client.get("/api/machines/M99/passport").status_code == 409

    # Nothing reaches the factory without approval.
    emulator.advance(5)
    catch_up(emulator, twin)
    plans = [e for e in emulator.sim.events if e.type is EventType.PLAN_APPLIED]
    assert len(plans) == 1
    assert not [c for c in bus.commands if c["type"] == "plan"]

    answer = client.post(f"/api/proposals/{proposal.id}/approve", json={})
    assert answer.status_code == 200, answer.text
    emulator.advance(1)
    catch_up(emulator, twin)
    plans = [e for e in emulator.sim.events if e.type is EventType.PLAN_APPLIED]
    assert len(plans) == 2 and plans[-1].details["planner"] == proposal.recommended
    assert client.post(f"/api/proposals/{proposal.id}/approve", json={}).status_code == 409

    view = client.get("/api/state").json()
    assert view["plan"] == {"planner": proposal.recommended, "version": 1}

    while not emulator.sim.finished:
        emulator.advance(30)
        catch_up(emulator, twin)
    state = twin.snapshot()
    assert {k: s.status for k, s in state.steps.items()} == emulator.sim.step_status
    assert twin.store.events(emulator.run_id) == emulator.sim.events
    repairs = client.get("/api/machines/M3/history").json()
    assert len(repairs) == 1 and repairs[0]["announced"] == 240
    kinds = [r["kind"] for r in twin.store.records(emulator.run_id)]
    assert kinds[:4] == ["command", "proposal", "approved", "command"]
    view = client.get("/api/state").json()
    assert view["in_sync"] and all(o["done"] for o in view["orders"])


def test_rejecting_leaves_the_factory_alone(reference: FactoryConfig) -> None:
    emulator, twin = start(reference, MemoryBus())
    emulator.advance(100)
    twin.break_machine("M4", 120)
    emulator.advance(1)
    proposal = twin.make_proposal()
    assert proposal is not None
    emulator.advance(0)
    assert emulator.slow  # the demo clock waits for the decision
    twin.reject(proposal.id)
    emulator.advance(10)
    assert not emulator.slow
    assert sum(e.type is EventType.PLAN_APPLIED for e in emulator.sim.events) == 1
    with pytest.raises(NotPossible):
        twin.approve(proposal.id)


def test_a_new_shift_starts_clean(reference: FactoryConfig) -> None:
    emulator, twin = start(reference, MemoryBus())
    emulator.advance(100)
    twin.break_machine("M3", 60)
    emulator.advance(1)
    first = emulator.run_id
    old = twin.make_proposal()
    twin.new_shift(seed=5)
    emulator.advance(0)
    assert emulator.run_id != first
    assert twin.snapshot().now == 0
    assert old is not None
    with pytest.raises(NotPossible, match="does not exist"):
        twin.approve(old.id)
    # A command for the old shift does nothing in the new one.
    emulator.handle({"type": "break", "run": first, "machine": "M1", "estimate": 10})
    assert emulator.sim.machine_status["M1"] is MachineStatus.IDLE


def test_a_restarted_twin_reads_the_shift_again(reference: FactoryConfig) -> None:
    bus, store = MemoryBus(), Store()
    emulator = Emulator(reference, bus, settings=FAST)
    emulator.advance(150)
    twin = TwinService(bus, store, settings=FAST, runs=10)
    emulator.heartbeat()
    emulator.advance(0)
    assert twin._sync.in_sync
    assert twin.snapshot().steps.keys() == emulator.sim.step_status.keys()
