"""The factory: a SimPy model that follows a plan and reports what happens as events."""

from __future__ import annotations

from collections.abc import Callable, Generator, Iterable, Mapping
from contextlib import suppress
from typing import Any

import simpy

from factory_twin.domain.models import (
    Event,
    EventType,
    FactoryState,
    Machine,
    MachineStatus,
    Operation,
    Order,
    Plan,
    StepStatus,
    op_key,
    step_minutes,
)
from factory_twin.sim.randomness import Outage, processing_factor

Process = Generator[simpy.Event, Any, None]


class PlanRejected(ValueError):
    """The plan does not fit the current state of the factory."""


class FactorySim:
    def __init__(
        self,
        machines: Iterable[Machine],
        orders: Iterable[Order],
        *,
        seed: int = 0,
        outages: Iterable[Outage] = (),
        processing_variation: float = 0.0,
        resume_interrupted: bool = False,
        on_event: Callable[[Event], None] | None = None,
        start: float = 0.0,
    ) -> None:
        self.env = simpy.Environment(initial_time=start)
        self.machines = {m.id: m for m in machines}
        self.orders: dict[str, Order] = {}
        self.events: list[Event] = []
        self._ops: dict[str, Operation] = {}
        self._seed = seed
        self._variation = processing_variation
        self._resume = resume_interrupted
        self._on_event = on_event

        self.machine_status = dict.fromkeys(self.machines, MachineStatus.IDLE)
        self.step_status: dict[str, StepStatus] = {}
        self._open_steps = 0
        self._released: set[str] = set()
        self._queues: dict[str, list[str]] = {m: [] for m in self.machines}
        self._progress: dict[str, float] = {}
        self._wake = {m: self.env.event() for m in self.machines}
        self._repaired: dict[str, simpy.Event] = {}
        self._unfinished: dict[str, tuple[Operation, float]] = {}

        for machine in self.machines.values():
            self._emit(EventType.MACHINE_REGISTERED, machine=machine.id, data=machine.model_dump())
        for order in orders:
            self.add_order(order)
        by_machine: dict[str, list[Outage]] = {}
        for outage in sorted(outages, key=lambda o: o.start):
            by_machine.setdefault(outage.machine, []).append(outage)
        self._workers = {m: self.env.process(self._work(m)) for m in self.machines}
        for machine_id, items in by_machine.items():
            self.env.process(self._fail(machine_id, items))

    @classmethod
    def from_state(
        cls,
        state: FactoryState,
        *,
        up_at: Mapping[str, float],
        seed: int = 0,
        processing_variation: float = 0.0,
        resume_interrupted: bool = False,
    ) -> FactorySim:
        """Continue from a snapshot. `up_at` says when each broken machine works again."""
        sim = cls(
            [m.machine for m in state.machines.values()],
            state.orders.values(),
            seed=seed,
            processing_variation=processing_variation,
            resume_interrupted=resume_interrupted,
            start=state.now,
        )
        for key, step in state.steps.items():
            sim.step_status[key] = step.status
            sim._open_steps -= step.status is StepStatus.DONE
        for machine_id, machine in state.machines.items():
            sim.machine_status[machine_id] = machine.status
            if machine.status is MachineStatus.DOWN:
                sim._repaired[machine_id] = sim.env.event()
                sim.env.process(sim._repair(machine_id, up_at[machine_id] - state.now))
            elif machine.step is not None:
                step = state.steps[machine.step]
                factor = processing_factor(seed, machine.step, processing_variation)
                op = step.operation.model_copy(update={"minutes": step.operation.minutes * factor})
                passed = state.now - (step.started or 0.0)
                rest = max(0.0, step_minutes(machine.machine, op) - passed)
                sim._unfinished[machine_id] = (step.operation, rest)
        return sim

    # Control

    @property
    def now(self) -> float:
        return float(self.env.now)

    @property
    def finished(self) -> bool:
        return self._open_steps == 0

    def add_order(self, order: Order) -> None:
        """Put an order in the order book. It can start once it is released."""
        if order.id in self.orders:
            raise ValueError(f"order {order.id} exists already")
        self.orders[order.id] = order
        for i, op in enumerate(order.operations):
            if op.step != i or op.order_id != order.id:
                raise ValueError(f"order {order.id} has badly numbered steps")
            self._ops[op.key] = op
            self.step_status[op.key] = StepStatus.PENDING
        self._open_steps += len(order.operations)
        self._emit(EventType.ORDER_CREATED, order=order.id, data=order.model_dump(mode="json"))
        self.env.process(self._release(order))

    def apply_plan(self, plan: Plan) -> None:
        """Replace the queues of all steps that have not started.

        Steps that started while the plan was being made are skipped. A plan that misses a
        waiting step is refused, because that step would never be done.
        """
        queues: dict[str, list[str]] = {m: [] for m in self.machines}
        seen: set[str] = set()
        for machine_id, keys in plan.sequences().items():
            if machine_id not in self.machines:
                raise PlanRejected(f"unknown machine {machine_id}")
            for key in keys:
                if key not in self._ops or key in seen:
                    raise PlanRejected(f"unknown or repeated step {key}")
                if self._ops[key].capability not in self.machines[machine_id].capabilities:
                    raise PlanRejected(f"{machine_id} cannot do {key}")
                seen.add(key)
                if self.step_status[key] is StepStatus.PENDING:
                    queues[machine_id].append(key)
        missing = {k for k, s in self.step_status.items() if s is StepStatus.PENDING} - seen
        if missing:
            raise PlanRejected(f"plan misses waiting steps: {sorted(missing)}")
        self._queues = queues
        self._emit(EventType.PLAN_APPLIED, data=plan.model_dump(mode="json"))
        self._wake_all()

    def break_machine(self, outage: Outage) -> bool:
        """Stop a machine now. Returns False if it is down already."""
        if self.machine_status[outage.machine] is MachineStatus.DOWN:
            return False
        self.env.process(self._fail(outage.machine, [outage]))
        return True

    def run_until(self, time: float) -> None:
        if time > self.now:
            self.env.run(until=time)

    def run_to_next(self, stop: Callable[[Event], bool], limit: float = 1e7) -> Event | None:
        """Advance until an event matches, all work is done, or time runs out."""
        seen = len(self.events)
        while not self.finished and self.env.peek() <= limit:
            self.env.step()
            for event in self.events[seen:]:
                if stop(event):
                    return event
            seen = len(self.events)
        return None

    def run(self, limit: float = 1e7) -> None:
        """Run until every order is finished."""
        self.run_to_next(lambda _: False, limit)
        if not self.finished:
            raise RuntimeError("the factory stopped before all orders were finished")

    # Inside the factory

    def _emit(
        self,
        type_: EventType,
        *,
        machine: str | None = None,
        order: str | None = None,
        step: int | None = None,
        data: dict[str, Any] | None = None,
    ) -> None:
        event = Event(
            id=len(self.events) + 1,
            time=self.now,
            type=type_,
            machine=machine,
            order=order,
            step=step,
            details=data or {},
        )
        self.events.append(event)
        if self._on_event:
            self._on_event(event)

    def _wake_all(self) -> None:
        for machine_id, event in self._wake.items():
            if not event.triggered:
                event.succeed()
                self._wake[machine_id] = self.env.event()

    def _release(self, order: Order) -> Process:
        yield self.env.timeout(max(0.0, order.release - self.now))
        self._released.add(order.id)
        self._emit(EventType.ORDER_RELEASED, order=order.id)
        self._wake_all()

    def _ready(self, op: Operation) -> bool:
        if op.order_id not in self._released:
            return False
        if op.step == 0:
            return True
        previous = self.orders[op.order_id].operations[op.step - 1]
        return self.step_status[previous.key] is StepStatus.DONE

    def _work(self, machine_id: str) -> Process:
        while True:
            # A failure interrupts the work. _fail has already put the step back in the queue.
            with suppress(simpy.Interrupt):
                queue = self._queues[machine_id]
                if machine_id in self._unfinished:
                    op, rest = self._unfinished.pop(machine_id)
                    yield self.env.timeout(rest)
                    self._complete(self.machines[machine_id], op)
                elif self.machine_status[machine_id] is MachineStatus.DOWN:
                    yield self._repaired[machine_id]
                elif not queue or not self._ready(self._ops[queue[0]]):
                    yield self._wake[machine_id]
                else:
                    op = self._ops[queue.pop(0)]
                    yield from self._process(self.machines[machine_id], op)

    def _process(self, machine: Machine, op: Operation) -> Process:
        where = {"machine": machine.id, "order": op.order_id, "step": op.step}
        self.step_status[op.key] = StepStatus.RUNNING
        self.machine_status[machine.id] = MachineStatus.SETUP
        self._emit(EventType.SETUP_STARTED, **where)  # type: ignore[arg-type]
        yield self.env.timeout(machine.setup_minutes)

        self.machine_status[machine.id] = MachineStatus.BUSY
        self._emit(EventType.STEP_STARTED, **where)  # type: ignore[arg-type]
        factor = processing_factor(self._seed, op.key, self._variation)
        total = op.minutes * machine.capabilities[op.capability] * factor
        share_done = self._progress.get(op.key, 0.0)
        begin = self.now
        try:
            yield self.env.timeout(total * (1 - share_done))
        except simpy.Interrupt:
            if self._resume:
                self._progress[op.key] = share_done + (self.now - begin) / total
            raise

        self._complete(machine, op)

    def _complete(self, machine: Machine, op: Operation) -> None:
        self.step_status[op.key] = StepStatus.DONE
        self._open_steps -= 1
        self.machine_status[machine.id] = MachineStatus.IDLE
        self._emit(EventType.STEP_FINISHED, machine=machine.id, order=op.order_id, step=op.step)
        if op.step == len(self.orders[op.order_id].operations) - 1:
            self._emit(EventType.ORDER_FINISHED, order=op.order_id)
        self._wake_all()

    def _fail(self, machine_id: str, outages: list[Outage]) -> Process:
        for outage in outages:
            if outage.start < self.now:
                continue  # The machine was still down when this one was due.
            yield self.env.timeout(outage.start - self.now)
            working = self.machine_status[machine_id] in (MachineStatus.SETUP, MachineStatus.BUSY)
            self.machine_status[machine_id] = MachineStatus.DOWN
            self._repaired[machine_id] = self.env.event()
            if working:
                last = next(e for e in reversed(self.events) if e.machine == machine_id and e.order)
                key = op_key(str(last.order), int(last.step or 0))
                self.step_status[key] = StepStatus.PENDING
                self._queues[machine_id].insert(0, key)
                self._emit(
                    EventType.STEP_INTERRUPTED,
                    machine=machine_id,
                    order=last.order,
                    step=last.step,
                )
            self._emit(
                EventType.MACHINE_DOWN, machine=machine_id, data={"estimate": outage.estimate}
            )
            self._workers[machine_id].interrupt()
            yield from self._repair(machine_id, outage.duration)

    def _repair(self, machine_id: str, minutes: float) -> Process:
        yield self.env.timeout(max(0.0, minutes))
        self.machine_status[machine_id] = MachineStatus.IDLE
        self._emit(EventType.MACHINE_UP, machine=machine_id)
        self._repaired[machine_id].succeed()
