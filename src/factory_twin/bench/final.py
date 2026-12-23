"""Writes every table and chart of the README and docs/results.md from the benchmark data."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Any

import numpy as np
from matplotlib.figure import Figure

from factory_twin.bench.report import NAMES, bootstrap_median, overview, summarize, table
from factory_twin.planners.rules import RULES
from factory_twin.viz.gantt import GRID, INK, MUTED, ON_TIME, SURFACE

Row = dict[str, Any]
Delays = dict[int, dict[str, float]]


def delays(rows: Sequence[Row], scenario: str) -> Delays:
    """Average delay per order set and planner."""
    result: Delays = {}
    for r in rows:
        if r["scenario"] == scenario:
            result.setdefault(r["seed"], {})[r["planner"]] = r["average_delay"]
    return result


def best_rule(sets: Delays) -> str:
    """The simple rule with the lowest median delay in this scenario."""
    return min(RULES, key=lambda rule: float(np.median([d[rule] for d in sets.values()])))


def against_rules(rows: Sequence[Row], titles: dict[str, str]) -> str:
    """How often each smart planner beats the rule that is best in the scenario."""
    planners = ("rl", "rl-best", "cpsat", "robust")
    lines = [
        "| Scenario | Best rule | " + " | ".join(NAMES[p] for p in planners) + " |",
        "|---|---|" + "---:|" * len(planners),
    ]
    for scenario, title in titles.items():
        sets = delays(rows, scenario)
        rule = best_rule(sets)
        cells = []
        for planner in planners:
            change = [d[planner] - d[rule] for d in sets.values()]
            better = sum(c < -0.05 for c in change)
            worse = sum(c > 0.05 for c in change)
            cells.append(f"{np.median(change):+.1f} min ({better} better, {worse} worse)")
        lines.append(f"| {scenario}: {title} | {NAMES[rule]} | " + " | ".join(cells) + " |")
    return "\n".join(lines)


def failed_cases(rows: Sequence[Row], count: int = 5) -> str:
    """The S1 order sets in which the optimizer loses most to one of the simple rules."""
    lost = []
    for seed, d in delays(rows, "S1").items():
        rule = min(RULES, key=lambda r: d[r])
        if d["cpsat"] - d[rule] > 0.05:
            lost.append((d["cpsat"] - d[rule], seed, rule, d))
    total = len(delays(rows, "S1"))
    text = (
        f"In {len(lost)} of {total} order sets of S1, at least one of the four simple rules beats "
        "the optimizer."
    )
    if not lost:
        return text
    lines = [
        text + " The largest gaps:\n",
        "| Order set | Optimizer (min) | Best rule on this set (min) | Rule | Oracle (min) |",
        "|---|---:|---:|---|---:|",
    ]
    for _, seed, rule, d in sorted(lost, reverse=True, key=lambda x: x[0])[:count]:
        lines.append(
            f"| {seed} | {d['cpsat']:.0f} | {d[rule]:.0f} | {NAMES[rule]} | {d['oracle']:.0f} |"
        )
    return "\n".join(lines)


def draw_main_scenario(rows: Sequence[Row], path: Path) -> None:
    """Median delay of each planner in S1, with a 95% confidence interval."""
    sets = delays(rows, "S1")
    planners = [p for p in NAMES if p in next(iter(sets.values()))]
    values = {p: [d[p] for d in sets.values()] for p in planners}
    planners.sort(key=lambda p: -float(np.median(values[p])))
    fig = Figure(figsize=(8, 0.42 * len(planners) + 0.9), facecolor=SURFACE, layout="constrained")
    ax = fig.subplots()
    for y, planner in enumerate(planners):
        middle = float(np.median(values[planner]))
        low, high = bootstrap_median(values[planner])
        color = MUTED if planner in ("wait", "oracle") else ON_TIME
        ax.barh(y, middle, height=0.6, color=color)
        ax.plot([low, high], [y, y], color=INK, linewidth=1.5)
        ax.annotate(f"{middle:.0f}", (high, y), xytext=(6, 0), textcoords="offset points",
                    va="center", color=INK, fontsize=10)  # fmt: skip
    ax.set_yticks(range(len(planners)), [NAMES[p] for p in planners])
    title = f"Average delay per order (min) when M3 fails for four hours, {len(sets)} order sets"
    ax.set_title(title, loc="left", color=INK, fontsize=11, x=0)
    ax.tick_params(axis="y", colors=INK, length=0, labelsize=10)
    ax.tick_params(axis="x", colors=MUTED, length=0)
    ax.grid(axis="x", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    for spine in ax.spines.values():
        spine.set_visible(False)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=160)


def blocks(rows: Sequence[Row], titles: dict[str, str]) -> dict[str, str]:
    """Texts for the places marked with `<!-- name -->`."""
    summary = summarize(rows)
    return {
        "S1": table(summary, "S1"),
        "all": overview(summary, titles),
        "rules": against_rules(rows, titles),
        "failed": failed_cases(rows),
    }
