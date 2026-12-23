"""The tables in the documents say what the benchmark data says."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from factory_twin.bench.final import against_rules, best_rule, blocks, delays, failed_cases
from factory_twin.bench.report import NAMES, read_rows, update_readme

DATA = Path(__file__).parents[1] / "experiments/results/dev/runs.csv"


def rows(values: dict[int, dict[str, float]]) -> list[dict[str, Any]]:
    return [
        {"scenario": "S1", "seed": seed, "planner": planner, "average_delay": delay}
        for seed, planners in values.items()
        for planner, delay in planners.items()
    ]


BASE = {"spt": 90.0, "edd": 80.0, "slack": 70.0, "rl": 50.0, "rl-best": 45.0, "robust": 41.0}
SETS = rows(
    {
        1: {**BASE, "fifo": 60.0, "cpsat": 40.0, "oracle": 35.0},
        2: {**BASE, "fifo": 30.0, "cpsat": 38.0, "oracle": 28.0},
        3: {**BASE, "fifo": 55.0, "cpsat": 40.0, "oracle": 39.0},
    }
)


def test_the_best_rule_and_the_wins_are_counted_right() -> None:
    assert best_rule(delays(SETS, "S1")) == "fifo"
    line = against_rules(SETS, {"S1": "M3 fails"}).splitlines()[-1]
    assert "First in, first out" in line
    assert "-15.0 min (2 better, 1 worse)" in line  # the optimizer: -20, +8 and -15


def test_lost_cases_are_shown() -> None:
    text = failed_cases(SETS)
    assert text.startswith("In 1 of 3 order sets")
    assert "| 2 | 38 | 30 | First in, first out | 28 |" in text


def test_only_marked_places_are_replaced(tmp_path: Path) -> None:
    page = tmp_path / "page.md"
    page.write_text("Before\n<!-- all -->\nold\n<!-- /all -->\nAfter\n", encoding="utf-8")
    update_readme(page, blocks(read_rows(DATA), {"S1": "M3 fails for four hours"}))
    text = page.read_text(encoding="utf-8")
    assert text.startswith("Before\n<!-- all -->\n| Scenario |") and text.endswith("After\n")
    assert "old" not in text and NAMES["cpsat"] in text
