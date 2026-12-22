"""Does planning for many repair times pay off? Both optimizers plan once, at the failure.

Each plan is then tested on the same 200 true repair times. Nobody replans, so the difference
comes from the plan alone. The benchmark covers the case with replanning.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from functools import partial
from pathlib import Path
from typing import Any

import numpy as np
from matplotlib.figure import Figure
from matplotlib.layout_engine import ConstrainedLayoutEngine

from factory_twin.bench.report import bootstrap_median
from factory_twin.bench.resume import run_jobs
from factory_twin.bench.runner import build_case, run_case
from factory_twin.bench.scenario import load_scenario
from factory_twin.domain.models import FactoryState, Plan
from factory_twin.planners.cpsat import CpSat
from factory_twin.planners.robust import RobustCpSat
from factory_twin.planners.rules import WaitForRepair
from factory_twin.sim.engine import FactorySim
from factory_twin.sim.kpis import order_finish_times
from factory_twin.sim.randomness import stream
from factory_twin.twin.whatif import worst_tenth
from factory_twin.viz.gantt import GRID, INK, MUTED, ON_TIME, SURFACE

CURVE = range(120, 421, 30)
"""Repair times for the chart."""


def average_delays(
    state: FactoryState, plan: Plan, up_at: Sequence[float], seed: int
) -> np.ndarray:
    """Average delay per order for each true end of the repair."""
    result = []
    for i, end in enumerate(up_at):
        sim = FactorySim.from_state(
            state, up_at={"M3": end}, seed=seed + i, processing_variation=0.1
        )
        sim.apply_plan(plan)
        sim.run()
        finish = {
            o.id: state.steps[o.operations[-1].key].finished or 0.0 for o in state.orders.values()
        }
        finish |= order_finish_times(sim.events)
        result.append(np.mean([max(0.0, finish[o.id] - o.due) for o in state.orders.values()]))
    return np.array(result)


def study_seed(seed: int, configs: Path, draws: int) -> dict[str, Any]:
    scenario, factory = load_scenario("S7", configs)
    case = build_case(scenario, factory, seed)
    states: list[FactoryState] = []
    run_case(case, WaitForRepair(), on_replan=lambda state, plan: states.append(state))
    low, high = scenario.outages[0].duration  # type: ignore[misc]
    repairs = stream(seed, "true repairs").uniform(low, high, draws)
    row: dict[str, Any] = {"seed": seed}
    for planner in (CpSat(), RobustCpSat()):
        plan, now = planner.plan(states[0]), states[0].now
        delays = average_delays(states[0], plan, [now + r for r in repairs], seed)
        curve = average_delays(states[0], plan, [now + r for r in CURVE], seed)
        row[planner.name] = {
            "average": float(delays.mean()),
            "worst_tenth": worst_tenth(delays),
            "by_repair_time": [round(float(d), 2) for d in curve],
        }
    return row


def run_study(
    seeds: Sequence[int],
    configs: Path,
    out: Path,
    draws: int,
    parallel: int,
    resume: Path | None = None,
) -> str:
    jobs = [(str(s), partial(study_seed, s, configs, draws)) for s in seeds]
    rows = run_jobs(jobs, parallel, resume)
    summary: dict[str, Any] = {"order_sets": len(rows), "repair_times": draws}
    for measure in ("average", "worst_tenth"):
        basic = [r["cpsat"][measure] for r in rows]
        robust = [r["robust"][measure] for r in rows]
        change = [b - a for a, b in zip(basic, robust, strict=True)]
        summary[measure] = {
            "cpsat": float(np.median(basic)),
            "robust": float(np.median(robust)),
            "change": float(np.median(change)),
            "change_ci": bootstrap_median(change),
            "robust_better": sum(c < 0 for c in change),
        }
    out.mkdir(parents=True, exist_ok=True)
    text = json.dumps({"summary": summary, "rows": rows}, indent=1)
    (out / "uncertainty.json").write_text(text + "\n", encoding="utf-8", newline="\n")
    draw_curves(rows, out / "uncertainty.png")
    lines = [
        "| Average delay per order (min) | Basic CP-SAT | Robust CP-SAT | Median change, 95% CI | "
        "Robust better |",
        "|---|---:|---:|---:|---:|",
    ]
    for measure, name in (("average", "All repair times"), ("worst_tenth", "Worst 10% of repairs")):
        s = summary[measure]
        low, high = s["change_ci"]
        lines.append(
            f"| {name} | {s['cpsat']:.1f} | {s['robust']:.1f} | {s['change']:+.1f} "
            f"({low:+.1f} to {high:+.1f}) | {s['robust_better']} of {len(rows)} |"
        )
    return "\n".join(lines)


def draw_curves(rows: Sequence[dict[str, Any]], path: Path) -> None:
    layout = ConstrainedLayoutEngine()
    fig = Figure(figsize=(8, 4.2), facecolor=SURFACE, layout=layout)
    ax = fig.subplots()
    hours = [m / 60 for m in CURVE]
    for name, label, color in (("cpsat", "Basic", ON_TIME), ("robust", "Robust", "#f47230")):
        values = np.median([r[name]["by_repair_time"] for r in rows], axis=0)
        ax.plot(hours, values, color=color, linewidth=2, solid_capstyle="round")
        ax.plot(hours[-1], values[-1], "o", color=color, markersize=8)
        ax.annotate(
            f"{label}, {values[-1]:.0f} min",
            (hours[-1], values[-1]),
            xytext=(10, 0),
            textcoords="offset points",
            va="center",
            color=INK,
            fontsize=10,
        )
    ax.axvline(4, color=MUTED, linewidth=1.5, dashes=(4, 3))
    ax.annotate("Announced: 4 hours", (4, 1), xycoords=("data", "axes fraction"), xytext=(6, -4),
                textcoords="offset points", va="top", color=MUTED, fontsize=9)  # fmt: skip
    ax.set_xlim(2, 8.1)
    ax.set_ylim(0)
    ax.set_xticks(range(2, 8))
    ax.set_xlabel("True repair time (hours)", color=MUTED)
    ax.set_title(
        "Average delay per order (min), if nobody replans", loc="left", color=INK, fontsize=11
    )
    ax.tick_params(colors=MUTED, length=0)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    for spine in ax.spines.values():
        spine.set_visible(False)
    fig.savefig(path, dpi=160)
