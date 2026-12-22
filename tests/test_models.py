from __future__ import annotations

import pytest
from pydantic import ValidationError

from factory_twin.domain import Assignment, Machine, Operation, Order, Plan, step_minutes


def test_step_time_includes_setup_and_machine_speed() -> None:
    op = Operation(order_id="A", step=0, capability="milling", minutes=40)
    machine = Machine(id="M4", capabilities={"milling": 1.25}, setup_minutes=5)
    assert step_minutes(machine, op) == 55


def test_plan_gives_the_sequence_per_machine() -> None:
    def item(order: str, start: float) -> Assignment:
        return Assignment(order_id=order, step=0, machine="M1", start=start, end=start + 1)

    plan = Plan(planner="test", created_at=0, assignments=(item("B", 5), item("A", 2)))
    assert plan.sequences() == {"M1": ["A/0", "B/0"]}


def test_an_order_needs_steps() -> None:
    with pytest.raises(ValidationError):
        Order(id="A", due=10, operations=())
