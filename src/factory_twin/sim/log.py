"""Event logs as JSON lines, one event per line."""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path

from factory_twin.domain.models import Event


def dump_events(events: Iterable[Event]) -> str:
    return "".join(e.model_dump_json() + "\n" for e in events)


def write_log(events: Iterable[Event], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(dump_events(events), encoding="utf-8", newline="\n")


def read_log(path: Path) -> list[Event]:
    lines = path.read_text(encoding="utf-8").splitlines()
    return [Event.model_validate_json(line) for line in lines if line]
