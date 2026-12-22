"""Checks every plan before it can reach the factory.

This file repeats some rules from the planners on purpose. It shares no scheduling code
with them, so a mistake there does not hide itself here.
"""

from __future__ import annotations

from itertools import pairwise

from factory_twin.domain.models import FactoryState, MachineStatus, Plan, StepStatus, step_minutes

TOLERANCE = 1e-6


def validate(plan: Plan, state: FactoryState) -> list[str]:
    """All reasons why the plan is impossible. An empty list means it is fine."""
    problems: list[str] = []
    planned = {a.key: a for a in plan.assignments}
    if len(planned) != len(plan.assignments):
        problems.append("a step is planned twice")

    waiting = {k for k, s in state.steps.items() if s.status is StepStatus.PENDING}
    problems += [f"{key} is missing" for key in sorted(waiting - set(planned))]
    problems += [f"{key} is not waiting" for key in sorted(set(planned) - waiting)]

    by_machine: dict[str, list[tuple[float, float, str]]] = {m: [] for m in state.machines}
    end_of: dict[str, float] = {}
    for key, step in state.steps.items():
        if step.status is StepStatus.RUNNING and step.machine and step.started is not None:
            machine = state.machines[step.machine].machine
            end = max(state.now, step.started + step_minutes(machine, step.operation))
            by_machine[step.machine].append((step.started, end, key))
            end_of[key] = end

    for key, a in planned.items():
        if key not in waiting:
            continue
        op = state.steps[key].operation
        if a.machine not in state.machines:
            problems.append(f"{key} is on unknown machine {a.machine}")
            continue
        where = state.machines[a.machine]
        if op.capability not in where.machine.capabilities:
            problems.append(f"{a.machine} cannot do {op.capability} for {key}")
            continue
        if a.end - a.start < step_minutes(where.machine, op) - TOLERANCE:
            problems.append(f"{key} gets too little time on {a.machine}")
        if a.start < max(state.now, state.orders[op.order_id].release) - TOLERANCE:
            problems.append(f"{key} starts too early")
        if where.status is MachineStatus.DOWN and where.down_since is not None:
            announced = where.down_since + (where.repair_estimate or 0)
            if a.start < announced - TOLERANCE:
                problems.append(f"{key} starts while {a.machine} is being repaired")
        by_machine[a.machine].append((a.start, a.end, key))
        end_of[key] = a.end

    for machine_id, slots in by_machine.items():
        for before, after in pairwise(sorted(slots)):
            if after[0] < before[1] - TOLERANCE:
                problems.append(f"{before[2]} and {after[2]} overlap on {machine_id}")
    for order in state.orders.values():
        for first, second in pairwise(order.operations):
            if (
                second.key in planned
                and first.key in end_of
                and planned[second.key].start < end_of[first.key] - TOLERANCE
            ):
                problems.append(f"{second.key} starts before {first.key} is finished")
    return problems
