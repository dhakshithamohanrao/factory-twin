"""Runs independent jobs side by side and can continue after an interruption."""

from __future__ import annotations

import json
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path


def run_jobs[T](
    jobs: Iterable[tuple[str, Callable[[], T]]], parallel: int, folder: Path | None = None
) -> list[T]:
    """Results in the order of the jobs, which are (name, function) pairs.

    With a folder, each finished job is saved there and not repeated next time. Use a new folder
    after changing the code or the settings.
    """

    def run(job: tuple[str, Callable[[], T]]) -> T:
        name, work = job
        if folder is None:
            return work()
        path = folder / f"{name}.json"
        if not path.exists():
            text = json.dumps(work())
            part = path.with_suffix(".part")
            part.write_text(text, encoding="utf-8")
            part.replace(path)
        result: T = json.loads(path.read_text(encoding="utf-8"))
        return result

    if folder is not None:
        folder.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(parallel) as pool:
        return list(pool.map(run, jobs))
