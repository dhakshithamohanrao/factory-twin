"""Scenarios: what goes wrong in a shift, read from YAML."""

from __future__ import annotations

from pathlib import Path

import yaml
from pydantic import Field

from factory_twin.config import FactoryConfig, OrderMix, draw_orders, load_factory
from factory_twin.domain.models import Frozen, Machine, Order
from factory_twin.passports.repository import load_machines
from factory_twin.sim.randomness import Outage, stream


class OutageSpec(Frozen):
    machine: str
    start: float
    duration: float | tuple[float, float]
    """True repair minutes, or a range from which each seed draws its own value."""
    estimate: float

    def draw(self, seed: int) -> Outage:
        if isinstance(self.duration, tuple):
            low, high = self.duration
            duration = float(stream(seed, "repair", self.machine).uniform(low, high))
        else:
            duration = self.duration
        return Outage(
            machine=self.machine, start=self.start, duration=duration, estimate=self.estimate
        )


class RushOrder(Frozen):
    arrival: float
    priority: int = 5
    lead_time: float
    """Due this many minutes after it arrives."""

    def draw(self, mix: OrderMix, seed: int, number: int) -> Order:
        order_id = f"R{number:02d}"
        template = draw_orders(mix.model_copy(update={"count": 1}), seed + 7919 * number)[0]
        operations = tuple(
            op.model_copy(update={"order_id": order_id}) for op in template.operations
        )
        return Order(
            id=order_id,
            release=self.arrival,
            due=self.arrival + self.lead_time,
            priority=self.priority,
            operations=operations,
        )


class Scenario(Frozen):
    name: str
    title: str
    tests: str
    factory: str = "reference"
    outages: tuple[OutageSpec, ...] = ()
    rush_orders: tuple[RushOrder, ...] = ()
    extra_machines: tuple[Machine, ...] = ()
    extra_known_to_first_plan: bool = Field(default=True)


def load_scenario(name: str, configs: Path) -> tuple[Scenario, FactoryConfig]:
    text = (configs / "scenarios" / f"{name.lower()}.yaml").read_text(encoding="utf-8")
    content = yaml.safe_load(text)
    if "extra_passports" in content:
        content["extra_machines"] = load_machines(configs / content.pop("extra_passports"))
    scenario = Scenario.model_validate(content)
    return scenario, load_factory(configs / f"{scenario.factory}.yaml")
