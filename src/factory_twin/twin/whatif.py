"""Tests a plan in simulation, starting from the current state of the twin."""

from __future__ import annotations

from collections.abc import Mapping

import numpy as np

from factory_twin.domain.models import FactoryState, Frozen, MachineStatus, Plan
from factory_twin.sim.engine import FactorySim
from factory_twin.sim.kpis import order_finish_times
from factory_twin.sim.randomness import stream
from factory_twin.twin.estimates import RepairModel


class Forecast(Frozen):
    """Delay over many simulated futures, in minutes."""

    runs: int
    average_delay: float
    """Median over the runs of the average delay per order."""
    average_delay_bad: float
    """Mean of the worst 10% of runs."""
    worst_order: float
    worst_order_bad: float
    late_orders: float
    late_share: dict[str, float]
    """For each order, the share of runs in which it is late."""


def simulate_plan(
    state: FactoryState,
    plan: Plan,
    *,
    repairs: Mapping[str, RepairModel] | None = None,
    runs: int = 100,
    variation: float = 0.1,
    seed: int = 0,
    resume_interrupted: bool = False,
) -> Forecast:
    """Run the plan many times with different repair and processing times.

    The same seed gives every plan the same futures, so plans can be compared directly.
    """
    repairs = repairs or {}
    up_at: dict[str, np.ndarray] = {}
    for machine_id, machine in state.machines.items():
        if machine.status is MachineStatus.DOWN and machine.down_since is not None:
            model = repairs.get(machine_id, RepairModel())
            totals = model.draw(
                machine.repair_estimate or 60.0,
                stream(seed, "what-if repair", machine_id),
                runs,
                state.now - machine.down_since,
            )
            up_at[machine_id] = machine.down_since + totals

    done = {
        o.id: state.steps[o.operations[-1].key].finished
        for o in state.orders.values()
        if state.steps[o.operations[-1].key].finished is not None
    }
    delays = np.zeros((runs, len(state.orders)))
    for i in range(runs):
        sim = FactorySim.from_state(
            state,
            up_at={m: float(times[i]) for m, times in up_at.items()},
            seed=seed + 1 + i,
            processing_variation=variation,
            resume_interrupted=resume_interrupted,
        )
        sim.apply_plan(plan)
        sim.run()
        finish = {**done, **order_finish_times(sim.events)}
        delays[i] = [max(0.0, float(finish[o.id] or 0) - o.due) for o in state.orders.values()]

    average, worst = delays.mean(axis=1), delays.max(axis=1)
    return Forecast(
        runs=runs,
        average_delay=float(np.median(average)),
        average_delay_bad=worst_tenth(average),
        worst_order=float(np.median(worst)),
        worst_order_bad=worst_tenth(worst),
        late_orders=float(np.median((delays > 0).sum(axis=1))),
        late_share={
            o: float(s) for o, s in zip(state.orders, (delays > 0).mean(axis=0), strict=True)
        },
    )


def worst_tenth(values: np.ndarray) -> float:
    """Average of the worst 10% of cases."""
    count = max(1, round(len(values) * 0.1))
    return float(np.sort(values)[-count:].mean())
