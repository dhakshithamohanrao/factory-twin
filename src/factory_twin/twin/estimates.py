"""What past failures say about the next repair. Uses events only."""

from __future__ import annotations

import math
from collections.abc import Iterable
from statistics import NormalDist

import numpy as np
from numpy.typing import NDArray

from factory_twin.domain.models import Event, EventType, Frozen

Floats = NDArray[np.float64]
PRIOR_SIGMA = 0.4
PRIOR_WEIGHT = 5
"""The prior counts like this many repairs, so a few unusual ones do not decide alone."""


class RepairModel(Frozen):
    """True repair time = announced time times a lognormal factor."""

    log_mean: float = 0.0
    log_sigma: float = PRIOR_SIGMA
    repairs: int = 0
    """Finished repairs behind this estimate."""

    def quantile(self, announced: float, share: float, elapsed: float = 0.0) -> float:
        """Total repair minutes not exceeded in this share of cases, given the time so far."""
        return float(self._at(announced, np.array([share]), elapsed)[0])

    def draw(
        self, announced: float, rng: np.random.Generator, size: int, elapsed: float = 0.0
    ) -> Floats:
        return self._at(announced, rng.random(size), elapsed)

    def _at(self, announced: float, shares: Floats, elapsed: float) -> Floats:
        normal = NormalDist(math.log(announced) + self.log_mean, self.log_sigma)
        passed = normal.cdf(math.log(elapsed)) if elapsed > 0 else 0.0
        # Only repairs longer than the time so far are still possible.
        levels = np.clip(passed + shares * (1 - passed), 1e-9, 1 - 1e-9)
        times = np.array([math.exp(normal.inv_cdf(float(p))) for p in levels])
        result: Floats = np.maximum(times, elapsed + 1.0)
        return result


class FailureHistory:
    """Collects repairs and running times per machine from the event stream."""

    def __init__(self, events: Iterable[Event] = ()) -> None:
        self._down: dict[str, Event] = {}
        self._log_ratios: dict[str, list[float]] = {}
        self.repairs: dict[str, list[dict[str, float]]] = {}
        self._up_since: dict[str, float] = {}
        self._running: dict[str, list[float]] = {}
        for event in events:
            self.apply(event)

    def apply(self, event: Event) -> None:
        machine = str(event.machine)
        if event.type is EventType.MACHINE_REGISTERED:
            self._up_since[machine] = event.time
            self._down.pop(machine, None)  # a new shift starts
        elif event.type is EventType.MACHINE_DOWN:
            self._down[machine] = event
            if machine in self._up_since:
                self._running.setdefault(machine, []).append(event.time - self._up_since[machine])
        elif event.type is EventType.MACHINE_UP and machine in self._down:
            down = self._down.pop(machine)
            took = max(event.time - down.time, 1e-3)
            self.repairs.setdefault(machine, []).append(
                {"start": down.time, "minutes": took, "announced": down.details["estimate"]}
            )
            ratio = math.log(took / float(down.details["estimate"]))
            self._log_ratios.setdefault(machine, []).append(ratio)
            self._up_since[machine] = event.time

    def repair_model(self, machine: str) -> RepairModel:
        """Blend of the machine's own repairs and a cautious default."""
        ratios = self._log_ratios.get(machine, [])
        n = len(ratios)
        mean = sum(ratios) / (n + PRIOR_WEIGHT)
        spread = PRIOR_WEIGHT * (PRIOR_SIGMA**2 + mean**2) + sum((r - mean) ** 2 for r in ratios)
        return RepairModel(
            log_mean=mean, log_sigma=math.sqrt(spread / (n + PRIOR_WEIGHT)), repairs=n
        )

    def mean_time_to_failure(self, machine: str) -> float | None:
        """Average running time before a failure, or None without any failure so far."""
        times = self._running.get(machine)
        return sum(times) / len(times) if times else None
