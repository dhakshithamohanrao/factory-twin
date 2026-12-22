"""Factories as YAML files, and random order sets drawn from them."""

from __future__ import annotations

from pathlib import Path

import yaml
from pydantic import Field

from factory_twin.domain.models import Frozen, Machine, Operation, Order
from factory_twin.passports.repository import load_machines
from factory_twin.sim.randomness import FailureModel, stream


class StepTemplate(Frozen):
    capability: str
    minutes: float = Field(gt=0)


class OrderMix(Frozen):
    count: int = Field(gt=0)
    steps: tuple[StepTemplate, ...]
    size_variation: float = Field(default=0, ge=0, lt=1)
    release_window: float = Field(default=0, ge=0)
    slack: float = 60
    customers: tuple[str, ...] = ()
    """Invented names, given to the orders in turn. They change nothing in the results."""
    priorities: dict[int, float] = Field(default_factory=lambda: {1: 1.0})


class FactoryConfig(Frozen):
    name: str
    shift_start: str = "08:00"
    machines: tuple[Machine, ...]
    """Read from the machine passports in the folder that the file names."""
    orders: OrderMix
    processing_variation: float = Field(default=0, ge=0)
    resume_interrupted: bool = False
    failures: dict[str, FailureModel] = Field(default_factory=dict)


def load_factory(path: Path) -> FactoryConfig:
    content = yaml.safe_load(path.read_text(encoding="utf-8"))
    if "passports" in content:
        content["machines"] = load_machines(path.parent / content.pop("passports"))
    return FactoryConfig.model_validate(content)


NO_DUE_DATE = 1e6


def draw_orders(mix: OrderMix, seed: int) -> list[Order]:
    """A random order set. Due dates are set later, from the first plan."""
    rng = stream(seed, "orders")
    priorities, shares = zip(*sorted(mix.priorities.items()), strict=True)
    releases = sorted(float(r) for r in rng.uniform(0, mix.release_window, mix.count).round())
    orders = []
    for i, release in enumerate(releases):
        order_id = f"O{i + 1:02d}"
        operations = tuple(
            Operation(
                order_id=order_id,
                step=n,
                capability=step.capability,
                minutes=max(
                    1,
                    round(
                        step.minutes * rng.uniform(1 - mix.size_variation, 1 + mix.size_variation)
                    ),
                ),
            )
            for n, step in enumerate(mix.steps)
        )
        orders.append(
            Order(
                id=order_id,
                release=release,
                due=NO_DUE_DATE,
                priority=int(rng.choice(priorities, p=shares)),
                customer=mix.customers[i % len(mix.customers)] if mix.customers else None,
                operations=operations,
            )
        )
    return orders
