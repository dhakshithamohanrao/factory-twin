"""An animation of the same shift with two planners, one above the other."""

from __future__ import annotations

import io
from collections.abc import Sequence
from pathlib import Path

from matplotlib.figure import Figure
from matplotlib.layout_engine import ConstrainedLayoutEngine
from PIL import Image

from factory_twin.bench.runner import Run
from factory_twin.domain.models import Assignment, Event, EventType, MachineStatus
from factory_twin.planners.problem import build_problem, schedule, tardiness
from factory_twin.sim.kpis import work_periods
from factory_twin.twin.state import StateTracker
from factory_twin.viz.gantt import SURFACE, clock, draw_gantt, legend


def forecast(
    events: Sequence[Event], now: float
) -> tuple[list[Assignment], dict[str, float], set[str]]:
    """What the twin expects at this moment.

    Returns the open steps, the expected end of each repair, and the orders that will be late.
    """
    state = StateTracker.replay(events).snapshot(now)
    problem = build_problem(state, freeze=0)
    slots = schedule(problem, problem.old_sequences)
    planned = [
        Assignment(order_id=t.order, step=t.step, machine=s.machine, start=s.start, end=s.end)
        for t, s in ((problem.tasks[k], s) for k, s in slots.items())
    ]
    repairs = {}
    for machine_id, machine in state.machines.items():
        until = problem.machine_free[machine_id]
        if machine.status is MachineStatus.DOWN:
            repairs[machine_id] = float(until)
        elif machine.step is not None:
            op = state.steps[machine.step].operation
            planned.append(
                Assignment(
                    order_id=op.order_id, step=op.step, machine=machine_id, start=now, end=until
                )
            )
    return planned, repairs, {o for o, t in tardiness(problem, slots).items() if t > 0}


def save_replay(runs: Sequence[tuple[str, Run]], path: Path, *, step: float = 15) -> None:
    end = max(p.end for _, run in runs for p in work_periods(run.events))
    failure = next(e.time for e in runs[0][1].events if e.type is EventType.MACHINE_DOWN)
    # Time stops twice at the failure: first with the old plan, then with the new one.
    frames: list[tuple[float, bool, int]] = []
    t = 0.0
    while t < end + step:
        if t <= failure < t + step:
            frames += [(failure, False, 2200), (failure, True, 2600)]
        elif t != failure:
            frames.append((min(t, end), True, 140))
        t += step
    frames[-1] = (end, True, 4000)

    images = []
    for now, replanned, _ in frames:
        layout = ConstrainedLayoutEngine(rect=(0, 0.06, 1, 0.94))
        fig = Figure(figsize=(10, 5.6), facecolor=SURFACE, layout=layout)
        for ax, (title, run) in zip(fig.subplots(len(runs)), runs, strict=True):
            events = [e for e in run.events if e.time <= now]
            if not replanned:
                down = next(i for i, e in enumerate(events) if e.type is EventType.MACHINE_DOWN)
                events = events[: down + 1]
            planned, repairs, late = forecast(events, now)
            count = f"{len(late)} late order{'' if len(late) == 1 else 's'}"
            draw_gantt(
                ax,
                events,
                run.case.orders,
                f"{title}  |  {clock(now)}  |  {count}",
                end=end,
                now=now,
                planned=planned,
                repairs=repairs,
                late=late,
            )
        legend(fig, planned=True)
        buffer = io.BytesIO()
        fig.savefig(buffer, dpi=90)
        images.append(Image.open(buffer).convert("P", palette=Image.Palette.ADAPTIVE, colors=64))
    path.parent.mkdir(parents=True, exist_ok=True)
    images[0].save(
        path,
        save_all=True,
        append_images=images[1:],
        duration=[ms for _, _, ms in frames],
        loop=0,
        optimize=True,
    )
