"""Results of one run, calculated from its event log."""

from __future__ import annotations

from collections.abc import Iterable, Sequence

from factory_twin.domain.models import Event, EventType, Frozen, Order


class Kpis(Frozen):
    average_delay: float
    worst_delay: float
    on_time_share: float
    makespan: float
    moved_steps: int
    utilization: dict[str, float]


class WorkPeriod(Frozen):
    """One bar of a Gantt chart. `order` is None while a machine is down."""

    machine: str
    start: float
    end: float
    order: str | None = None
    step: int | None = None
    completed: bool = True


def work_periods(events: Iterable[Event]) -> list[WorkPeriod]:
    """Turn the log into bars. Periods still open at the end of the log are closed there."""
    open_work: dict[str, Event] = {}
    open_down: dict[str, Event] = {}
    periods: list[WorkPeriod] = []
    last = 0.0

    def close(start: Event, end: float, completed: bool) -> None:
        periods.append(
            WorkPeriod(
                machine=str(start.machine),
                start=start.time,
                end=end,
                order=start.order,
                step=start.step,
                completed=completed,
            )
        )

    for e in events:
        last = max(last, e.time)
        machine = str(e.machine)
        if e.type is EventType.SETUP_STARTED:
            open_work[machine] = e
        elif e.type in (EventType.STEP_FINISHED, EventType.STEP_INTERRUPTED):
            close(open_work.pop(machine), e.time, e.type is EventType.STEP_FINISHED)
        elif e.type is EventType.MACHINE_DOWN:
            open_down[machine] = e
        elif e.type is EventType.MACHINE_UP:
            close(open_down.pop(machine), e.time, True)
    for start in [*open_work.values(), *open_down.values()]:
        close(start, last, False)
    return sorted(periods, key=lambda p: (p.start, p.machine))


def order_finish_times(events: Iterable[Event]) -> dict[str, float]:
    return {str(e.order): e.time for e in events if e.type is EventType.ORDER_FINISHED}


def count_moved_steps(events: Iterable[Event]) -> int:
    """Steps that ran on another machine than the first plan containing them said."""
    planned: dict[str, str] = {}
    actual: dict[str, str] = {}
    for e in events:
        if e.type is EventType.PLAN_APPLIED:
            for a in e.details["assignments"]:
                planned.setdefault(f"{a['order_id']}/{a['step']}", a["machine"])
        elif e.type is EventType.STEP_FINISHED:
            actual[f"{e.order}/{e.step}"] = str(e.machine)
    return sum(planned.get(key, machine) != machine for key, machine in actual.items())


def calculate_kpis(events: Sequence[Event], orders: Iterable[Order]) -> Kpis:
    """Delay is the time after the due date, and zero for orders that are early."""
    finish = order_finish_times(events)
    orders = list(orders)
    missing = [o.id for o in orders if o.id not in finish]
    if missing:
        raise ValueError(f"unfinished orders: {missing}")
    delays = [max(0.0, finish[o.id] - o.due) for o in orders]
    makespan = max(finish.values())
    busy = {str(e.machine): 0.0 for e in events if e.type is EventType.MACHINE_REGISTERED}
    for period in work_periods(events):
        if period.order is not None:
            busy[period.machine] += period.end - period.start
    return Kpis(
        average_delay=sum(delays) / len(delays),
        worst_delay=max(delays),
        on_time_share=sum(d <= 1e-6 for d in delays) / len(delays),
        makespan=makespan,
        moved_steps=count_moved_steps(events),
        utilization={m: b / makespan for m, b in busy.items()},
    )
