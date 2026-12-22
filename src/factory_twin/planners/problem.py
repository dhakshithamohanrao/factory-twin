"""What is left to decide, in whole minutes. Every planner starts from this."""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from factory_twin.domain.models import (
    Assignment,
    FactoryState,
    MachineState,
    MachineStatus,
    Order,
    Plan,
    StepStatus,
    step_minutes,
)

FREEZE_MINUTES = 15
Sequences = dict[str, list[str]]


@dataclass(frozen=True)
class Task:
    """A step that has not started."""

    key: str
    order: str
    step: int
    minutes: Mapping[str, int]
    """Machine time including setup, for each machine that can do the step."""


@dataclass(frozen=True)
class Slot:
    machine: str
    start: int
    end: int


@dataclass
class Problem:
    now: int
    orders: dict[str, Order]
    tasks: dict[str, Task]
    """Open tasks, with the steps of one order in sequence."""
    machine_free: dict[str, int]
    order_ready: dict[str, int]
    finished: dict[str, float]
    """Finish time of orders with no open task left."""
    old_sequences: Sequences
    frozen: dict[str, Slot] = field(default_factory=dict)
    fixed: frozenset[str] = frozenset()
    """Machines that must work through their old sequence, with nothing added."""

    @property
    def old_machine(self) -> dict[str, str]:
        return {key: m for m, keys in self.old_sequences.items() for key in keys}

    def tasks_by_order(self) -> dict[str, list[Task]]:
        result: dict[str, list[Task]] = {}
        for task in self.tasks.values():
            result.setdefault(task.order, []).append(task)
        return result


Restrict = Callable[[Problem], Problem]
"""Adds the wishes of the person who plans, such as a machine that must be left alone."""


def ceil(value: float) -> int:
    return math.ceil(value - 1e-6)


def expected_up(state: MachineState, now: float) -> float:
    """When a machine should work again. For an overdue repair, add a quarter of the time so far."""
    if state.down_since is None or state.repair_estimate is None:
        return now
    announced = state.down_since + state.repair_estimate
    if announced > now:
        return announced
    return now + max(15.0, 0.25 * (now - state.down_since))


def build_problem(
    state: FactoryState,
    *,
    freeze: int = FREEZE_MINUTES,
    up_at: Mapping[str, float] | None = None,
    factors: Mapping[str, float] | None = None,
    restrict: Restrict | None = None,
) -> Problem:
    """Read the state. `up_at` and `factors` replace estimates, for planners that know more."""
    up_at, factors = up_at or {}, factors or {}
    now = ceil(state.now)

    def minutes(machine_id: str, key: str) -> int:
        op = state.steps[key].operation
        op = op.model_copy(update={"minutes": op.minutes * factors.get(key, 1.0)})
        return ceil(step_minutes(state.machines[machine_id].machine, op))

    machine_free = {}
    for machine_id, machine in state.machines.items():
        free: float = now
        if machine.status is MachineStatus.DOWN:
            free = up_at.get(machine_id, expected_up(machine, state.now))
        elif machine.step is not None:
            started = state.steps[machine.step].started or 0.0
            free = max(now + 1, started + minutes(machine_id, machine.step))
        machine_free[machine_id] = max(now, ceil(free))

    tasks: dict[str, Task] = {}
    order_ready: dict[str, int] = {}
    finished: dict[str, float] = {}
    for order in state.orders.values():
        ready: float = max(now, order.release)
        for op in order.operations:
            step = state.steps[op.key]
            if step.status is StepStatus.RUNNING:
                ready = machine_free[str(step.machine)]
            elif step.status is StepStatus.PENDING:
                able = {
                    m: minutes(m, op.key)
                    for m, s in state.machines.items()
                    if op.capability in s.machine.capabilities
                }
                if not able:
                    raise ValueError(f"no machine offers {op.capability}, needed by {op.key}")
                tasks[op.key] = Task(op.key, order.id, op.step, able)
        order_ready[order.id] = ceil(ready)
        last = state.steps[order.operations[-1].key]
        if last.status is StepStatus.DONE:
            finished[order.id] = last.finished or 0.0
        elif last.status is StepStatus.RUNNING:
            finished[order.id] = ready

    old = state.plan.sequences() if state.plan else {}
    old = {m: [k for k in old.get(m, []) if k in tasks] for m in state.machines}
    problem = Problem(now, dict(state.orders), tasks, machine_free, order_ready, finished, old)
    down = {m for m, s in state.machines.items() if s.status is MachineStatus.DOWN}
    _freeze_next_steps(problem, freeze, down)
    return restrict(problem) if restrict else problem


def _freeze_next_steps(problem: Problem, freeze: int, down: set[str]) -> None:
    """Fix what starts within the next minutes, because the shop floor is preparing it."""
    if freeze <= 0 or not any(problem.old_sequences.values()):
        return
    planned = {key for keys in problem.old_sequences.values() for key in keys}
    slots = schedule(problem, problem.old_sequences, only=planned)
    closed_machines, closed_orders = set(down), set[str]()
    for key, slot in sorted(slots.items(), key=lambda item: (item[1].start, item[1].end, item[0])):
        order = problem.tasks[key].order
        late = slot.start >= problem.now + freeze
        if late or slot.machine in closed_machines or order in closed_orders:
            closed_machines.add(slot.machine)
            closed_orders.add(order)
            continue
        problem.frozen[key] = slot
        problem.machine_free[slot.machine] = slot.end
        problem.order_ready[order] = slot.end
        del problem.tasks[key]
        problem.old_sequences[slot.machine].remove(key)
        if not any(t.order == order for t in problem.tasks.values()):
            problem.finished[order] = slot.end


def schedule(
    problem: Problem, sequences: Mapping[str, Sequence[str]], *, only: set[str] | None = None
) -> dict[str, Slot]:
    """Start every task as early as its machine sequence and its order allow."""
    wanted = set(problem.tasks) if only is None else only
    position = dict.fromkeys(sequences, 0)
    machine_free, order_ready = dict(problem.machine_free), dict(problem.order_ready)
    waiting = {
        o: [t.key for t in tasks if t.key in wanted]
        for o, tasks in problem.tasks_by_order().items()
    }
    slots: dict[str, Slot] = {}
    progress = True
    while progress:
        progress = False
        for machine, keys in sequences.items():
            while position[machine] < len(keys):
                task = problem.tasks[keys[position[machine]]]
                if waiting[task.order][0] != task.key:
                    break
                start = max(machine_free[machine], order_ready[task.order])
                slot = Slot(machine, start, start + task.minutes[machine])
                slots[task.key] = slot
                machine_free[machine] = order_ready[task.order] = slot.end
                waiting[task.order].pop(0)
                position[machine] += 1
                progress = True
    if set(slots) != wanted:
        raise ValueError(f"the sequences cannot be carried out: {sorted(wanted - set(slots))}")
    return slots


def tardiness(problem: Problem, slots: Mapping[str, Slot]) -> dict[str, float]:
    """Minutes late for each order."""
    finish = dict(problem.finished)
    for order, tasks in problem.tasks_by_order().items():
        finish[order] = slots[tasks[-1].key].end
    return {o: max(0.0, t - problem.orders[o].due) for o, t in finish.items()}


def make_plan(
    problem: Problem, sequences: Mapping[str, Sequence[str]], planner: str, **info: Any
) -> Plan:
    slots = {**problem.frozen, **schedule(problem, sequences)}
    assignments = []
    for key, slot in sorted(slots.items(), key=lambda item: (item[1].start, item[0])):
        order, step = key.rsplit("/", 1)
        assignments.append(
            Assignment(
                order_id=order, step=int(step), machine=slot.machine, start=slot.start, end=slot.end
            )
        )
    return Plan(planner=planner, created_at=problem.now, assignments=tuple(assignments), info=info)
