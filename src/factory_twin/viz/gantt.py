"""Gantt charts from event logs."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")

from matplotlib.figure import Figure
from matplotlib.layout_engine import ConstrainedLayoutEngine
from matplotlib.patches import Patch

from factory_twin.domain.models import Assignment, Event, EventType, Order
from factory_twin.sim.kpis import order_finish_times, work_periods

SURFACE, INK, MUTED, GRID = "#ffffff", "#191919", "#666666", "#e6e6e6"
ON_TIME, LATE, DOWN = "#257de0", "#dc3c3d", "#d4d4d4"


def clock(minutes: float, shift_start: str = "08:00") -> str:
    hours, mins = map(int, shift_start.split(":"))
    total = hours * 60 + mins + round(minutes)
    return f"{total // 60 % 24:02d}:{total % 60:02d}"


def draw_gantt(
    ax: Any,
    events: Sequence[Event],
    orders: Sequence[Order],
    title: str,
    *,
    end: float | None = None,
    now: float | None = None,
    planned: Sequence[Assignment] = (),
    repairs: Mapping[str, float] | None = None,
    late: set[str] | None = None,
    shift_start: str = "08:00",
) -> None:
    """Bars for past work, and pale bars for `planned` steps and `repairs` after `now`."""
    if late is None:
        finish = order_finish_times(events)
        late = {o.id for o in orders if finish.get(o.id, 0) > o.due + 1e-6}
    machines = [str(e.machine) for e in events if e.type is EventType.MACHINE_REGISTERED]
    row = {m: i for i, m in enumerate(machines)}
    periods = work_periods(events, now or 0)
    end = end or max(p.end for p in periods)

    def bar(machine: str, start: float, stop: float, **style: Any) -> None:
        ax.barh(row[machine], stop - start, left=start, height=0.62, linewidth=1.5, **style)

    def label(machine: str, start: float, stop: float, text: str, color: str) -> None:
        if stop - start > end * 0.026:
            ax.text((start + stop) / 2, row[machine], text, ha="center", va="center", fontsize=6.5,
                    color=color)  # fmt: skip

    for p in periods:
        if p.order is None:
            bar(p.machine, p.start, p.end, color=DOWN, edgecolor=MUTED, hatch="////")
            continue
        color = LATE if p.order in late else ON_TIME
        filled = p.outcome != "lost"
        # Work that was cut off by a failure is lost, so it is drawn as an outline.
        bar(p.machine, p.start, p.end, facecolor=color if filled else SURFACE,
            edgecolor=SURFACE if filled else color)  # fmt: skip
        label(p.machine, p.start, p.end, p.order, SURFACE if filled else INK)
    for machine, until in (repairs or {}).items():
        bar(machine, now or 0, until, color=DOWN, alpha=0.4, edgecolor=MUTED, hatch="////")
    for a in planned:
        color = LATE if a.order_id in late else ON_TIME
        bar(a.machine, a.start, a.end, color=color, alpha=0.3, edgecolor=SURFACE)
        label(a.machine, a.start, a.end, a.order_id, INK)
    if now is not None:
        ax.axvline(now, color=INK, linewidth=1.5)

    ax.set_yticks(range(len(machines)), machines)
    ax.invert_yaxis()
    ax.set_xlim(0, end * 1.01)
    ticks = list(range(0, int(end) + 1, 60 if end <= 900 else 120))
    ax.set_xticks(ticks, [clock(t, shift_start) for t in ticks])
    ax.tick_params(colors=MUTED, labelsize=8, length=0)
    ax.grid(axis="x", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    for spine in ax.spines.values():
        spine.set_visible(False)
    ax.set_title(title, loc="left", fontsize=10, color=INK)


def legend(fig: Any, *, planned: bool = False) -> None:
    items = [
        Patch(color=ON_TIME, label="Order on time"),
        Patch(color=LATE, label="Order late"),
        Patch(facecolor=SURFACE, edgecolor=MUTED, label="Work lost by a failure"),
        Patch(facecolor=DOWN, edgecolor=MUTED, hatch="////", label="Machine down"),
    ]
    if planned:
        items.insert(2, Patch(color=ON_TIME, alpha=0.3, label="Planned"))
    fig.legend(handles=items, loc="lower center", ncols=len(items), frameon=False, fontsize=8,
               labelcolor=MUTED)  # fmt: skip


def save_gantt(panels: Sequence[tuple[str, Sequence[Event], Sequence[Order]]], path: Path) -> None:
    """One chart below the other, on the same time axis."""
    layout = ConstrainedLayoutEngine(rect=(0, 0.16 / len(panels), 1, 1 - 0.16 / len(panels)))
    fig = Figure(figsize=(11, 2.9 * len(panels) + 0.5), facecolor=SURFACE, layout=layout)
    axes = fig.subplots(len(panels), squeeze=False)[:, 0]
    end = max(p.end for _, events, _ in panels for p in work_periods(events))
    for ax, (title, events, orders) in zip(axes, panels, strict=True):
        draw_gantt(ax, events, orders, title, end=end)
    legend(fig)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=160)
