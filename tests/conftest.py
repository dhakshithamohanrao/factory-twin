from __future__ import annotations

import os
from pathlib import Path

# Each test process would otherwise reserve memory for one thread per core.
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

import pytest

from factory_twin.config import FactoryConfig, load_factory
from factory_twin.domain import Assignment, Machine, Order, Plan

ROOT = Path(__file__).parents[1]


@pytest.fixture(scope="session")
def reference() -> FactoryConfig:
    return load_factory(ROOT / "configs" / "reference.yaml")


def queue_plan(orders: list[Order], machines: list[Machine], choice: int = 0) -> Plan:
    """A valid plan that takes orders one after another. `choice` varies the machines."""
    assignments, clock = [], 0.0
    for order in orders:
        for op in order.operations:
            able = [m.id for m in machines if op.capability in m.capabilities]
            machine = able[(choice + op.step + len(assignments)) % len(able)]
            assignments.append(
                Assignment(
                    order_id=order.id, step=op.step, machine=machine, start=clock, end=clock + 1
                )
            )
            clock += 1
    return Plan(planner="test", created_at=0, assignments=tuple(assignments))
