"""The twin's view of the factory, built from events and nothing else."""

from __future__ import annotations

from collections.abc import Iterable

from factory_twin.domain.models import (
    Event,
    EventType,
    FactoryState,
    Machine,
    MachineState,
    MachineStatus,
    Order,
    Plan,
    StepState,
    StepStatus,
    op_key,
)


class StateTracker:
    def __init__(self) -> None:
        self.state = FactoryState()

    @classmethod
    def replay(cls, events: Iterable[Event]) -> StateTracker:
        tracker = cls()
        for event in events:
            tracker.apply(event)
        return tracker

    def snapshot(self, now: float | None = None) -> FactoryState:
        """A copy that later events do not change."""
        copy = self.state.model_copy(deep=True)
        if now is not None:
            copy.now = max(copy.now, now)
        return copy

    def apply(self, event: Event) -> None:
        state = self.state
        state.now = max(state.now, event.time)
        match event.type:
            case EventType.MACHINE_REGISTERED:
                machine = Machine.model_validate(event.details)
                state.machines[machine.id] = MachineState(machine=machine)
            case EventType.ORDER_CREATED:
                order = Order.model_validate(event.details)
                state.orders[order.id] = order
                for op in order.operations:
                    state.steps[op.key] = StepState(operation=op)
            case EventType.PLAN_APPLIED:
                state.plan = Plan.model_validate(event.details)
            case EventType.SETUP_STARTED:
                machine_state, step = self._where(event)
                machine_state.status, machine_state.step = MachineStatus.SETUP, step.operation.key
                step.status, step.machine = StepStatus.RUNNING, event.machine
                step.started = event.time
            case EventType.STEP_STARTED:
                self._where(event)[0].status = MachineStatus.BUSY
            case EventType.STEP_FINISHED:
                machine_state, step = self._where(event)
                machine_state.status, machine_state.step = MachineStatus.IDLE, None
                step.status, step.finished = StepStatus.DONE, event.time
            case EventType.STEP_INTERRUPTED:
                machine_state, step = self._where(event)
                machine_state.step = None
                step.status, step.machine, step.started = StepStatus.PENDING, None, None
            case EventType.MACHINE_DOWN:
                machine_state = state.machines[str(event.machine)]
                machine_state.status = MachineStatus.DOWN
                machine_state.down_since = event.time
                machine_state.repair_estimate = float(event.details["estimate"])
            case EventType.MACHINE_UP:
                machine_state = state.machines[str(event.machine)]
                machine_state.status = MachineStatus.IDLE
                machine_state.down_since = machine_state.repair_estimate = None
            case EventType.ORDER_RELEASED | EventType.ORDER_FINISHED:
                pass  # Release times are in the order, and finishing follows from the steps.

    def _where(self, event: Event) -> tuple[MachineState, StepState]:
        if event.machine is None or event.order is None or event.step is None:
            raise ValueError(f"event {event.id} ({event.type}) names no machine and step")
        return self.state.machines[event.machine], self.state.steps[op_key(event.order, event.step)]
