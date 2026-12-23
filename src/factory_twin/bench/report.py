"""Benchmark over many order sets, and its tables."""

from __future__ import annotations

import csv
import json
import platform
from collections.abc import Iterable, Sequence
from functools import partial
from importlib.metadata import version
from pathlib import Path
from typing import Any

import numpy as np

from factory_twin.bench.resume import run_jobs
from factory_twin.bench.runner import PLANNERS, RL_SEEDS, build_case, make_planner, run_case
from factory_twin.bench.scenario import load_scenario

DEV_SEEDS = range(1000, 1200)
TEST_SEEDS = range(900_000, 900_200)
"""Kept for the final benchmark. Never used while building or tuning."""

Row = dict[str, Any]
NAMES = {
    "wait": "Wait for repair",
    "fifo": "First in, first out",
    "spt": "Shortest time first",
    "edd": "Earliest due date",
    "slack": "Least slack first",
    "rl": "Learned policy",
    "rl-best": "Learned policy, best of 100 tries",
    "cpsat": "CP-SAT, least total delay",
    "cpsat-worst": "CP-SAT, protect the worst order",
    "robust": "Robust CP-SAT",
    "oracle": "Oracle (knows the future)",
} | {name: f"Learned policy, seed {name[-1]}" for name in RL_SEEDS}


def run_seed(scenario_name: str, seed: int, planners: Sequence[str], configs: Path) -> list[Row]:
    scenario, factory = load_scenario(scenario_name, configs)
    case = build_case(scenario, factory, seed)
    rows = []
    for name in planners:
        run = run_case(case, make_planner(name, case))
        k = run.kpis
        rows.append(
            {
                "scenario": scenario.name,
                "seed": seed,
                "planner": name,
                "average_delay": round(k.average_delay, 3),
                "priority_delay": round(k.priority_delay, 3),
                "worst_delay": round(k.worst_delay, 3),
                "on_time_share": round(k.on_time_share, 4),
                "moved_steps": k.moved_steps,
                "makespan": round(k.makespan, 3),
                "utilization": round(sum(k.utilization.values()) / len(k.utilization), 4),
                "replans": len(run.replan_seconds),
                "slowest_replan_seconds": round(max(run.replan_seconds, default=0.0), 3),
            }
        )
    return rows


def run_benchmark(
    jobs: Iterable[tuple[str, int]],
    configs: Path,
    parallel: int,
    resume: Path | None = None,
    planners: Sequence[str] = PLANNERS,
) -> list[Row]:
    def job(scenario: str, seed: int) -> list[Row]:
        rows = run_seed(scenario, seed, planners, configs)
        print(f"{scenario} seed {seed} done", flush=True)
        return rows

    # Threads are enough, because the solver works outside Python's lock.
    named = [(f"{s}-{seed}", partial(job, s, seed)) for s, seed in jobs]
    return [row for rows in run_jobs(named, parallel, resume) for row in rows]


def read_rows(path: Path) -> list[Row]:
    """The rows of an earlier benchmark."""
    texts = {"scenario", "planner"}
    with path.open(encoding="utf-8", newline="") as file:
        return [
            {k: v if k in texts else json.loads(v) for k, v in row.items()}
            for row in csv.DictReader(file)
        ]


def merge(old: Sequence[Row], new: Sequence[Row]) -> list[Row]:
    """Order sets are repeatable, so planners can join an earlier benchmark later."""

    def key(row: Row) -> tuple[Any, ...]:
        return row["scenario"], row["seed"], row["planner"]

    order = {name: i for i, name in enumerate((*PLANNERS, *RL_SEEDS))}
    rows = {key(r): r for r in [*old, *new]}
    return sorted(rows.values(), key=lambda r: (r["scenario"], r["seed"], order[r["planner"]]))


def bootstrap_median(values: Sequence[float], repeats: int = 10_000) -> tuple[float, float]:
    """95% confidence interval of the median."""
    data = np.asarray(values)
    picks = np.random.default_rng(0).integers(0, len(data), (repeats, len(data)))
    low, high = np.percentile(np.median(data[picks], axis=1), [2.5, 97.5])
    return float(low), float(high)


def summarize(rows: Sequence[Row], baseline: str = "wait") -> list[Row]:
    """Medians per scenario and planner, and the paired difference with the baseline."""
    summary = []
    for scenario in dict.fromkeys(r["scenario"] for r in rows):
        mine = [r for r in rows if r["scenario"] == scenario]
        base = {r["seed"]: r for r in mine if r["planner"] == baseline}
        for planner in dict.fromkeys(r["planner"] for r in mine):
            group = [r for r in mine if r["planner"] == planner]
            item: Row = {"scenario": scenario, "planner": planner, "order_sets": len(group)}
            for metric in (
                "average_delay",
                "priority_delay",
                "worst_delay",
                "on_time_share",
                "moved_steps",
            ):
                item[metric] = float(np.median([r[metric] for r in group]))
            item["slowest_replan_seconds"] = max(r["slowest_replan_seconds"] for r in group)
            for metric in ("average_delay", "worst_delay"):
                change = [r[metric] - base[r["seed"]][metric] for r in group]
                item[f"{metric}_change"] = float(np.median(change))
                item[f"{metric}_change_ci"] = bootstrap_median(change)
            summary.append(item)
    return summary


def table(summary: Sequence[Row], scenario: str) -> str:
    lines = [
        "| Planner | Average delay (min) | Worst order (min) | Change in worst order, 95% CI | "
        "On time | Moved steps | Slowest replan (s) |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for r in summary:
        if r["scenario"] != scenario:
            continue
        low, high = r["worst_delay_change_ci"]
        change = (
            ""
            if r["planner"] == "wait"
            else f"{r['worst_delay_change']:+.0f} ({low:+.0f} to {high:+.0f})"
        )
        lines.append(
            f"| {NAMES[r['planner']]} | {r['average_delay']:.0f} | {r['worst_delay']:.0f} | "
            f"{change} | {r['on_time_share']:.0%} | {r['moved_steps']:.0f} | "
            f"{r['slowest_replan_seconds']:.1f} |"
        )
    return "\n".join(lines)


def overview(summary: Sequence[Row], titles: dict[str, str]) -> str:
    planners = list(dict.fromkeys(r["planner"] for r in summary))
    value = {(r["scenario"], r["planner"]): r["average_delay"] for r in summary}
    lines = [
        "| Scenario | " + " | ".join(NAMES[p] for p in planners) + " |",
        "|---|" + "---:|" * len(planners),
    ]
    for scenario, title in titles.items():
        cells = " | ".join(
            f"{value[scenario, p]:.0f}" if (scenario, p) in value else "" for p in planners
        )
        lines.append(f"| {scenario}: {title} | {cells} |")
    return "\n".join(lines)


def write_results(rows: Sequence[Row], folder: Path, titles: dict[str, str]) -> list[Row]:
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / "runs.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    summary = summarize(rows)
    info = {
        "python": platform.python_version(),
        "ortools": version("ortools"),
        "summary": summary,
    }
    (folder / "summary.json").write_text(json.dumps(info, indent=1) + "\n", encoding="utf-8")
    parts = ["# Benchmark results\n", "Written by `factory-twin bench`. Do not edit.\n"]
    parts += ["## Median average delay per order (min)\n", overview(summary, titles) + "\n"]
    for scenario, title in titles.items():
        n = next(r["order_sets"] for r in summary if r["scenario"] == scenario)
        parts += [f"## {scenario}: {title}\n", f"Medians over {n} order sets.\n"]
        parts += [table(summary, scenario) + "\n"]
    (folder / "results.md").write_text("\n".join(parts), encoding="utf-8", newline="\n")
    return summary


def update_readme(readme: Path, blocks: dict[str, str]) -> None:
    """Replace the text between `<!-- name -->` and `<!-- /name -->`."""
    text = readme.read_text(encoding="utf-8")
    for name, block in blocks.items():
        start, end = f"<!-- {name} -->", f"<!-- /{name} -->"
        if start not in text:
            continue
        before, rest = text.split(start, 1)
        text = f"{before}{start}\n{block}\n{end}{rest.split(end, 1)[1]}"
    readme.write_text(text, encoding="utf-8", newline="\n")
