"""Planners without optimization: wait for the repair, and four dispatching rules."""

from __future__ import annotations

from collections.abc import Callable
from typing import Protocol

from factory_twin.domain.models import FactoryState, Plan
from factory_twin.planners.problem import (
    Problem,
    Restrict,
    Sequences,
    Task,
    build_problem,
    make_plan,
)


class Planner(Protocol):
    """Every planner turns a state into a plan for all steps that have not started."""

    @property
    def name(self) -> str: ...

    def plan(self, state: FactoryState) -> Plan: ...


class WaitForRepair:
    """Keeps every step on its machine and in its old sequence. New orders go to the back."""

    name = "wait"

    def plan(self, state: FactoryState) -> Plan:
        problem = build_problem(state)
        return make_plan(problem, keep_old_sequences(problem), self.name)


def keep_old_sequences(problem: Problem) -> Sequences:
    sequences = {m: list(keys) for m, keys in problem.old_sequences.items()}
    load = {
        m: problem.machine_free[m] + sum(problem.tasks[k].minutes[m] for k in keys)
        for m, keys in sequences.items()
    }
    known = problem.old_machine
    for task in problem.tasks.values():
        if task.key not in known:
            machine = min(task.minutes, key=lambda m: (load[m] + task.minutes[m], m))
            sequences[machine].append(task.key)
            load[machine] += task.minutes[machine]
    return sequences


Rule = Callable[[Problem, Task, int], tuple[float, ...]]
"""Lower goes first. The number is the time at which the task became ready."""


def work_left(problem: Problem, task: Task) -> int:
    """Minutes this order still needs from this step on, on its fastest machines."""
    later = (t for t in problem.tasks.values() if t.order == task.order and t.step >= task.step)
    return sum(min(t.minutes.values()) for t in later)


RULES: dict[str, Rule] = {
    "fifo": lambda problem, task, ready: (ready,),
    "spt": lambda problem, task, ready: (min(task.minutes.values()),),
    "edd": lambda problem, task, ready: (problem.orders[task.order].due,),
    "slack": lambda problem, task, ready: (
        problem.orders[task.order].due - work_left(problem, task),
    ),
}


class Dispatching:
    """Gives the next free machine a ready step, chosen by a simple rule.

    fifo: first in, first out. spt: shortest processing time. edd: earliest due date.
    slack: least time left until the due date after subtracting the work left.
    """

    def __init__(self, rule: str, restrict: Restrict | None = None) -> None:
        self.name = rule
        self._rule = RULES[rule]
        self._restrict = restrict

    def plan(self, state: FactoryState) -> Plan:
        problem = build_problem(state, restrict=self._restrict)
        return make_plan(problem, dispatch(problem, self._rule), self.name)


def dispatch(problem: Problem, rule: Rule) -> Sequences:
    sequences: Sequences = {m: [] for m in problem.machine_free}
    machine_free, ready = dict(problem.machine_free), dict(problem.order_ready)
    waiting = problem.tasks_by_order()
    queue = {m: list(problem.old_sequences[m]) for m in problem.fixed}
    while waiting:
        options = [
            (max(machine_free[m], ready[order]), tasks[0], m)
            for order, tasks in waiting.items()
            for m in tasks[0].minutes
            if m not in queue or queue[m][:1] == [tasks[0].key]
        ]
        start = min(option[0] for option in options)
        _, task, machine = min(
            (o for o in options if o[0] == start),
            key=lambda o: (*rule(problem, o[1], ready[o[1].order]), o[1].key, o[1].minutes[o[2]]),
        )
        sequences[machine].append(task.key)
        if machine in queue:
            queue[machine].pop(0)
        machine_free[machine] = ready[task.order] = start + task.minutes[machine]
        waiting[task.order].pop(0)
        if not waiting[task.order]:
            del waiting[task.order]
    return sequences
