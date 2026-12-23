"""What the planner asks for, as data. The language model fills this in, and code applies it."""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import replace
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from factory_twin.domain.models import FactoryState, MachineStatus, Plan
from factory_twin.planners.problem import Problem, Task

Goal = Literal["least_total_delay", "protect_worst_order", "robust_to_repair_time"]
URGENT = 20
"""How much more a minute of delay counts for an order that must be on time."""


class Wishes(BaseModel):
    model_config = ConfigDict(extra="forbid")

    on_time_orders: list[str] = Field(default_factory=list)
    on_time_customers: list[str] = Field(default_factory=list)
    leave_alone: list[str] = Field(default_factory=list)
    """Machines whose schedule must stay as it is."""
    do_not_use: list[str] = Field(default_factory=list)
    """Machines that must get no work."""
    goals: list[Goal] = Field(default_factory=list)
    not_possible: list[str] = Field(default_factory=list)
    """Parts of the request that none of the fields can express."""


def form() -> dict[str, Any]:
    """The JSON schema for the model. Every field is required, so that it forgets none."""
    schema = Wishes.model_json_schema()
    return {**schema, "required": list(schema["properties"])}


class Checked(BaseModel):
    """Wishes that refer to real orders and machines, and that the planner really mentioned."""

    on_time: list[str] = Field(default_factory=list)
    leave_alone: list[str] = Field(default_factory=list)
    do_not_use: list[str] = Field(default_factory=list)
    goals: list[Goal] = Field(default_factory=list)
    ignored: list[str] = Field(default_factory=list)
    """What could not be used, for the planner to read."""


def plain(text: str) -> str:
    """Ignores capitals, accents and leading zeros, so "o7" is O07 and "Mueller" is Müller."""
    text = text.lower().replace("ß", "ss")
    for umlaut, letters in (("ä", "ae"), ("ö", "oe"), ("ü", "ue")):
        text = text.replace(umlaut, letters[0]).replace(letters, letters[0])
    return re.sub(r"\b([a-z])0+(?=\d)", r"\1", text)


def mentions(text: str, name: str) -> bool:
    return re.search(rf"(?<!\w){re.escape(plain(name))}(?!\w)", plain(text)) is not None


QUOTED = re.compile(r"""(?<!\w)'(.*?)'(?!\w)|["“”„«»](.*?)["“”„«»]""", re.DOTALL)


def own_words(request: str) -> str:
    """The request without quoted text, because a quote is somebody else's wish.

    What introduces the quote goes too, such as "Weber writes:". A quoted name such as 'O05'
    stays, because that is only a way of writing it.
    """

    result, position = "", 0
    for match in QUOTED.finditer(request):
        text = match[1] or match[2] or ""
        before = request[position : match.start()]
        if len(text.split()) <= 1:
            result += f"{before} {text} "
        else:
            result += re.sub(r"[^.!?\n]*:\s*$", "", before) + " "
        position = match.end()
    return result + request[position:]


def check(wishes: Wishes, request: str, state: FactoryState) -> Checked:
    """Drop everything that is unknown or that the planner did not write.

    A wish that comes from anywhere else, such as a customer's note, has no name in the request.
    """
    result = Checked(goals=list(dict.fromkeys(wishes.goals)), ignored=list(wishes.not_possible))
    own = own_words(request)
    by_customer: dict[str, list[str]] = {}
    for order in state.orders.values():
        if order.customer:
            by_customer.setdefault(order.customer.lower(), []).append(order.id)

    def known(names: Iterable[str], real: Iterable[str]) -> list[str]:
        spelled = {plain(r): r for r in real}
        found = []
        for name in dict.fromkeys(names):
            if plain(name) not in spelled:
                result.ignored.append(f"{name} does not exist")
            elif not mentions(request, name):
                result.ignored.append(f"{name} is not in the request")
            elif not mentions(own, name):
                result.ignored.append(f"{name} is only in quoted text")
            else:
                found.append(spelled[plain(name)])
        return found

    def working(machines: list[str]) -> list[str]:
        """Models take "M3 is broken" for a wish. The plans take the repair into account anyway."""
        down = [m for m in machines if state.machines[m].status is MachineStatus.DOWN]
        result.ignored += [f"{m} is broken, so it only gets work after its repair" for m in down]
        return [m for m in machines if m not in down]

    result.on_time = known(wishes.on_time_orders, state.orders)
    for customer in known(wishes.on_time_customers, by_customer):
        result.on_time += [o for o in by_customer[customer] if o not in result.on_time]
    result.leave_alone = working(known(wishes.leave_alone, state.machines))
    result.do_not_use = working(known(wishes.do_not_use, state.machines))
    return result


class Restriction:
    """Applies the wishes to the planning problem. `conflicts` tells what was not possible."""

    def __init__(self, wishes: Checked) -> None:
        self.wishes = wishes
        self.conflicts: list[str] = []

    def __call__(self, problem: Problem) -> Problem:
        old, conflicts = problem.old_machine, []
        keep = set(self.wishes.leave_alone) - set(self.wishes.do_not_use)
        avoid = set(self.wishes.do_not_use)
        tasks: dict[str, Task] = {}
        for key, task in problem.tasks.items():
            if old.get(key) in keep:
                able = {m: t for m, t in task.minutes.items() if m == old[key]}
            else:
                able = {m: t for m, t in task.minutes.items() if m not in avoid | keep}
            if not able:
                only = sorted(task.minutes)
                conflicts.append(f"{key} can only run on {' or '.join(only)}")
                able = dict(task.minutes)
                keep -= set(only)  # a new step has to fit in, so the sequence cannot stay fixed
            tasks[key] = replace(task, minutes=able)
        orders = {
            o: order.model_copy(update={"priority": order.priority * URGENT})
            if o in self.wishes.on_time
            else order
            for o, order in problem.orders.items()
        }
        self.conflicts = conflicts
        return replace(problem, tasks=tasks, orders=orders, fixed=frozenset(keep))


def broken_wishes(plan: Plan, state: FactoryState, wishes: Checked, frozen: set[str]) -> list[str]:
    """Checks a finished plan against the wishes, without using the planning code."""
    problems = []
    now = plan.machine_of()
    for machine in wishes.do_not_use:
        used = [k for k, m in now.items() if m == machine and k not in frozen]
        problems += [f"{k} uses {machine}" for k in used]
    old = state.plan.sequences() if state.plan else {}
    for machine in set(wishes.leave_alone) - set(wishes.do_not_use):
        before = [k for k in old.get(machine, []) if k in now]
        if plan.sequences().get(machine, []) != before:
            problems.append(f"the sequence on {machine} has changed")
    return problems
