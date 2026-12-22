from __future__ import annotations

import numpy as np
import pytest

from factory_twin.config import FactoryConfig, draw_orders
from factory_twin.sim.randomness import FailureModel, draw_outages, processing_factor, stream

MODEL = FailureModel(mean_time_to_failure=300, median_repair=60)


def test_distributions_have_the_configured_centre() -> None:
    rng = stream(1, "test")
    failures = [MODEL.time_to_failure(rng) for _ in range(20_000)]
    repairs = [MODEL.repair_time(rng) for _ in range(20_000)]
    assert np.mean(failures) == pytest.approx(300, rel=0.02)
    assert np.median(repairs) == pytest.approx(60, rel=0.03)
    assert np.mean(repairs) > np.median(repairs)  # a few repairs are very long


def test_streams_are_separate() -> None:
    """Adding a machine or changing its repairs leaves the other failures alone."""
    one = draw_outages(5, {"A": MODEL}, 3000)
    both = draw_outages(5, {"A": MODEL, "B": MODEL}, 3000)
    assert [o for o in both if o.machine == "A"] == one
    assert {o.machine for o in both} == {"A", "B"}
    assert processing_factor(5, "O01/0", 0.1) != processing_factor(5, "O01/1", 0.1)
    assert processing_factor(5, "O01/0", 0) == 1


def test_orders_repeat_and_vary(reference: FactoryConfig) -> None:
    assert draw_orders(reference.orders, 3) == draw_orders(reference.orders, 3)
    assert draw_orders(reference.orders, 3) != draw_orders(reference.orders, 4)
    assert len(draw_orders(reference.orders, 3)) == 12
