from functools import partial
from pathlib import Path

import pytest

from factory_twin.bench.resume import run_jobs


def test_finished_jobs_are_not_repeated_after_a_crash(tmp_path: Path) -> None:
    calls: list[int] = []
    broken = {2}

    def work(i: int) -> list[int]:
        calls.append(i)
        if i in broken:
            raise MemoryError
        return [i]

    jobs = [(str(i), partial(work, i)) for i in range(4)]
    with pytest.raises(MemoryError):
        run_jobs(jobs, 1, tmp_path)
    broken.clear()
    assert run_jobs(jobs, 1, tmp_path) == [[0], [1], [2], [3]]
    assert calls.count(0) == 1
    assert calls.count(2) == 2
