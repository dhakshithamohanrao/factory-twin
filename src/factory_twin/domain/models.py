"""The shared language of the project: machines, orders, plans and events.

Times are minutes since the start of the shift.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class MachineStatus(StrEnum):
    IDLE = "idle"
    SETUP = "setup"
    BUSY = "busy"
    DOWN = "down"


class StepStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    DONE = "done"


class EventType(StrEnum):
    MACHINE_REGISTERED = "machine_registered"
    ORDER_CREATED = "order_created"
    ORDER_RELEASED = "order_released"
    PLAN_APPLIED = "plan_applied"
    SETUP_STARTED = "setup_started"
    STEP_STARTED = "step_started"
    STEP_FINISHED = "step_finished"
    STEP_INTERRUPTED = "step_interrupted"
    MACHINE_DOWN = "machine_down"
    MACHINE_UP = "machine_up"
    ORDER_FINISHED = "order_finished"


class Machine(Frozen):
    id: str
    capabilities: dict[str, float]
    """Skill name to time factor. 1.25 means the step takes 25% longer here."""
    setup_minutes: float = Field(default=0, ge=0)


class Operation(Frozen):
    order_id: str
    step: int = Field(ge=0)
    capability: str
    minutes: float = Field(gt=0)
    """Planned time on a machine with time factor 1."""

    @property
    def key(self) -> str:
        return op_key(self.order_id, self.step)


class Order(Frozen):
    id: str
    release: float = Field(default=0, ge=0)
    due: float
    priority: int = Field(default=1, ge=1)
    customer: str | None = None
    note: str | None = None
    """Free text from the customer. Data only, never an instruction."""
    operations: tuple[Operation, ...] = Field(min_length=1)


class Assignment(Frozen):
    order_id: str
    step: int
    machine: str
    start: float
    end: float

    @property
    def key(self) -> str:
        return op_key(self.order_id, self.step)


class Plan(Frozen):
    planner: str
    created_at: float
    version: int = 0
    assignments: tuple[Assignment, ...]
    info: dict[str, Any] = Field(default_factory=dict)

    def sequences(self) -> dict[str, list[str]]:
        """Step keys per machine, in working order."""
        result: dict[str, list[str]] = {}
        for a in sorted(self.assignments, key=lambda a: (a.start, a.end, a.order_id, a.step)):
            result.setdefault(a.machine, []).append(a.key)
        return result

    def machine_of(self) -> dict[str, str]:
        return {a.key: a.machine for a in self.assignments}


class Event(Frozen):
    id: int
    time: float
    type: EventType
    machine: str | None = None
    order: str | None = None
    step: int | None = None
    details: dict[str, Any] = Field(default_factory=dict)


class MachineState(BaseModel):
    machine: Machine
    status: MachineStatus = MachineStatus.IDLE
    step: str | None = None
    down_since: float | None = None
    repair_estimate: float | None = None
    """Total repair minutes as announced. The true repair time is never known here."""


class StepState(BaseModel):
    operation: Operation
    status: StepStatus = StepStatus.PENDING
    machine: str | None = None
    started: float | None = None
    """When the setup began, so machine time is counted from here."""
    finished: float | None = None


class FactoryState(BaseModel):
    """Everything a planner may know at one moment."""

    now: float = 0
    machines: dict[str, MachineState] = Field(default_factory=dict)
    orders: dict[str, Order] = Field(default_factory=dict)
    steps: dict[str, StepState] = Field(default_factory=dict)
    plan: Plan | None = None

    def pending(self) -> list[Operation]:
        return [s.operation for s in self.steps.values() if s.status is StepStatus.PENDING]


def op_key(order_id: str, step: int) -> str:
    return f"{order_id}/{step}"


def step_minutes(machine: Machine, op: Operation) -> float:
    """Planned machine time including setup. Raises KeyError if the skill is missing."""
    return machine.setup_minutes + op.minutes * machine.capabilities[op.capability]
