"""The learning curves of all seeds, and which seed stands for the method."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from matplotlib.figure import Figure
from matplotlib.layout_engine import ConstrainedLayoutEngine

from factory_twin.rl.policy import Policy
from factory_twin.viz.gantt import GRID, INK, MUTED, ON_TIME, SURFACE

POLICIES = Path(__file__).parent / "policies"
LABELS = {"fifo": "First in, first out", "edd": "Earliest due date", "slack": "Least slack"}


def read_curves(folder: Path = POLICIES) -> list[dict[str, Any]]:
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(folder.glob("curve-*.json"))]


def median_seed(curves: list[dict[str, Any]]) -> int:
    """The middle seed on the validation situations, so that luck does not decide."""
    ranked = sorted(curves, key=lambda c: (c["points"][-1]["delay"], c["seed"]))
    return int(ranked[len(ranked) // 2]["seed"])


def load_policy(seed: int | None = None, folder: Path = POLICIES) -> Policy:
    if seed is None:
        seed = median_seed(read_curves(folder))
    return Policy.load(folder / f"policy-{seed}.npz")


def draw_learning_curves(path: Path, folder: Path = POLICIES) -> None:
    curves = read_curves(folder)
    middle = median_seed(curves)
    fig = Figure(figsize=(8, 4.4), facecolor=SURFACE, layout=ConstrainedLayoutEngine())
    ax = fig.subplots()
    references = {k: v for k, v in curves[0]["references"].items() if k in LABELS}
    last = max(p["steps"] for p in curves[0]["points"]) / 1000
    for name, delay in references.items():
        ax.axhline(delay, color=MUTED, linewidth=1.2, dashes=(4, 3))
        ax.annotate(
            f"{LABELS[name]}, {delay:.1f}",
            (1, delay),
            xycoords=("axes fraction", "data"),
            xytext=(-4, 4),
            textcoords="offset points",
            ha="right",
            color=MUTED,
            fontsize=9,
        )
    for curve in sorted(curves, key=lambda c: c["seed"] == middle):
        chosen = curve["seed"] == middle
        points = [p for p in curve["points"] if p["steps"] > 0]
        ax.plot(
            [p["steps"] / 1000 for p in points],
            [p["delay"] for p in points],
            color=ON_TIME,
            linewidth=2 if chosen else 1.2,
            alpha=1 if chosen else 0.45,
        )
    final = next(c for c in curves if c["seed"] == middle)["points"][-1]["delay"]
    ax.plot(last, final, "o", color=ON_TIME, markersize=8, clip_on=False)
    ax.annotate(
        f"Median seed, {final:.1f}",
        (last, final),
        xytext=(0, -16),
        textcoords="offset points",
        ha="right",
        color=INK,
        fontsize=10,
    )
    starts: dict[str, float] = {}
    for p in curves[0]["points"]:
        starts.setdefault(p["level"], p["steps"] / 1000)
    names = {"failure": "with failures", "varied": "varied load"}
    for level, start in starts.items():
        if start > 0:
            ax.axvline(start, color=GRID, linewidth=1.2)
        if level == "tiny":
            continue  # too short for a label
        ax.annotate(names[level], (start, 1), xycoords=("data", "axes fraction"), xytext=(5, -4),
                    textcoords="offset points", va="top", color=MUTED, fontsize=9)  # fmt: skip
    values = [p["delay"] for c in curves for p in c["points"] if p["steps"] > 0]
    low, high = min(values), max([*references.values()])
    ax.set_ylim(low - 0.15 * (high - low), high + 0.15 * (high - low))
    ax.set_xlim(0, last)
    ax.set_xlabel("Training decisions (thousands)", color=MUTED)
    ax.set_title(
        f"Delay per order (min, weighted by priority) in unseen situations, {len(curves)} seeds",
        loc="left",
        color=INK,
        fontsize=11,
    )
    ax.tick_params(colors=MUTED, length=0)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    for spine in ax.spines.values():
        spine.set_visible(False)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=160)
