"""Random numbers that do not depend on the plan.

Each cause of randomness has its own stream, keyed by what it belongs to. Two planners
that run the same seed therefore meet the same failures, repairs and processing times.
"""

from __future__ import annotations

import math
import zlib

import numpy as np
from pydantic import Field

from factory_twin.domain.models import Frozen


def stream(seed: int, *names: str) -> np.random.Generator:
    return np.random.default_rng([seed, *(zlib.crc32(n.encode()) for n in names)])


class FailureModel(Frozen):
    """Weibull time to failure and lognormal repair time, in minutes."""

    mean_time_to_failure: float = Field(gt=0)
    weibull_shape: float = Field(default=2.0, gt=0)
    median_repair: float = Field(gt=0)
    repair_sigma: float = Field(default=0.6, ge=0)

    def time_to_failure(self, rng: np.random.Generator) -> float:
        scale = self.mean_time_to_failure / math.gamma(1 + 1 / self.weibull_shape)
        return float(scale * rng.weibull(self.weibull_shape))

    def repair_time(self, rng: np.random.Generator) -> float:
        return float(rng.lognormal(math.log(self.median_repair), self.repair_sigma))


class Outage(Frozen):
    machine: str
    start: float = Field(ge=0)
    duration: float = Field(gt=0)
    """True repair time. Only the simulator may read this."""
    estimate: float = Field(gt=0)
    """What the technician says when the machine stops."""


def draw_outages(
    seed: int, models: dict[str, FailureModel], horizon: float, *, announce_median: bool = True
) -> list[Outage]:
    """Random failures for each machine up to the horizon, in time order."""
    outages: list[Outage] = []
    for machine, model in models.items():
        failures, repairs = stream(seed, "failure", machine), stream(seed, "repair", machine)
        clock = model.time_to_failure(failures)
        while clock < horizon:
            duration = model.repair_time(repairs)
            estimate = model.median_repair if announce_median else duration
            outages.append(
                Outage(machine=machine, start=clock, duration=duration, estimate=estimate)
            )
            clock += duration + model.time_to_failure(failures)
    return sorted(outages, key=lambda o: (o.start, o.machine))


def processing_factor(seed: int, key: str, variation: float) -> float:
    """How much longer or shorter one step really takes, with mean about 1."""
    if variation == 0:
        return 1.0
    return float(np.clip(stream(seed, "processing", key).normal(1, variation), 0.5, 1.5))
