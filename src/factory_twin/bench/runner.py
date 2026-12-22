"""Runs one shift of one scenario with one planner. All planners meet the same shift."""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass, field

from factory_twin.bench.scenario import Scenario
from factory_twin.config import FactoryConfig, draw_orders
from factory_twin.domain.models import Event, EventType, FactoryState, Machine, Order, Plan
from factory_twin.planners.cpsat import CpSat, Oracle, SolverSettings, Weights
from factory_twin.planners.problem import expected_up
from factory_twin.planners.robust import RobustCpSat
from factory_twin.planners.rules import RULES, Dispatching, Planner, WaitForRepair
from factory_twin.planners.validator import validate
from factory_twin.rl.policy import RlPlanner
from factory_twin.rl.results import load_policy
from factory_twin.sim.engine import FactorySim
from factory_twin.sim.kpis import Kpis, calculate_kpis
from factory_twin.sim.randomness import Outage, processing_factor
from factory_twin.twin.state import StateTracker

PLANNERS = ("wait", *RULES, "rl", "rl-best", "cpsat", "cpsat-worst", "robust", "oracle")
RL_SEEDS = tuple(f"rl-{i}" for i in range(5))
"""All trained policies. The planner "rl" is the median one of them."""
WORST_FIRST = Weights(worst=10)
"""Puts the latest order first. One minute there counts like ten minutes elsewhere."""
FIRST_PLAN = SolverSettings(seconds=600, work_limit=6)
"""Counts work instead of time. The due dates follow from this plan, so it must be repeatable."""


@dataclass(frozen=True)
class Case:
    """One shift with everything that will happen in it, fixed before any planner runs."""

    scenario: Scenario
    factory: FactoryConfig
    seed: int
    machines: tuple[Machine, ...]
    orders: tuple[Order, ...]
    rush_orders: tuple[Order, ...]
    outages: tuple[Outage, ...]
    first_plan: Plan


@dataclass
class Run:
    case: Case
    planner: str
    events: list[Event]
    kpis: Kpis
    replan_seconds: list[float] = field(default_factory=list)
    plans: list[Plan] = field(default_factory=list)
    replanned_at: list[float] = field(default_factory=list)


def build_case(
    scenario: Scenario, factory: FactoryConfig, seed: int, settings: SolverSettings = FIRST_PLAN
) -> Case:
    """Draw the orders, plan them well for a day without trouble, and set the due dates."""
    machines = factory.machines + scenario.extra_machines
    known = machines if scenario.extra_known_to_first_plan else factory.machines
    # A due date of zero makes lateness equal to finish time, so all orders finish early.
    orders = [o.model_copy(update={"due": 0.0}) for o in draw_orders(factory.orders, seed)]
    state = StateTracker.replay(FactorySim(known, orders).events).state
    first_plan = CpSat(settings=settings, name="first plan").plan(state)
    finish = {
        a.order_id: a.end for a in first_plan.assignments if a.step == len(factory.orders.steps) - 1
    }
    return Case(
        scenario=scenario,
        factory=factory,
        seed=seed,
        machines=machines,
        orders=tuple(
            o.model_copy(update={"due": finish[o.id] + factory.orders.slack}) for o in orders
        ),
        rush_orders=tuple(
            r.draw(factory.orders, seed, i + 1) for i, r in enumerate(scenario.rush_orders)
        ),
        outages=tuple(o.draw(seed) for o in scenario.outages),
        first_plan=first_plan,
    )


def make_planner(
    name: str, case: Case, weights: Weights | None = None, settings: SolverSettings | None = None
) -> Planner:
    if name == "wait":
        return WaitForRepair()
    if name in RULES:
        return Dispatching(name)
    if name == "cpsat":
        return CpSat(weights, settings)
    if name == "cpsat-worst":
        return CpSat(weights or WORST_FIRST, settings, name)
    if name == "robust":
        return RobustCpSat(weights=weights, settings=settings)
    if name == "rl-best":
        return RlPlanner(load_policy(), samples=100, name=name)
    if name == "rl" or name in RL_SEEDS:
        seed = None if name == "rl" else int(name.removeprefix("rl-"))
        return RlPlanner(load_policy(seed), name=name)
    if name == "oracle":
        steps = [op.key for o in (*case.orders, *case.rush_orders) for op in o.operations]
        factors = {
            key: processing_factor(case.seed, key, case.factory.processing_variation)
            for key in steps
        }
        up_at = {o.machine: o.start + o.duration for o in case.outages}
        return Oracle(up_at, factors, weights, settings)
    raise ValueError(f"unknown planner {name}")


def run_case(
    case: Case, planner: Planner, on_replan: Callable[[FactoryState, Plan], None] | None = None
) -> Run:
    """Follow the shift and replan at every failure, repair, rush order and overdue repair.

    The factory waits while the planner thinks, so planning time is measured but costs no
    production time.
    """
    tracker = StateTracker()
    sim = FactorySim(
        case.machines,
        case.orders,
        seed=case.seed,
        outages=case.outages,
        processing_variation=case.factory.processing_variation,
        resume_interrupted=case.factory.resume_interrupted,
        on_event=tracker.apply,
    )
    sim.apply_plan(case.first_plan)
    run = Run(case, planner.name, sim.events, kpis=None)  # type: ignore[arg-type]
    rush = sorted(case.rush_orders, key=lambda o: o.release)

    def replan() -> None:
        state = tracker.snapshot(sim.now)
        begin = time.perf_counter()
        plan = planner.plan(state)
        run.replan_seconds.append(time.perf_counter() - begin)
        plan = plan.model_copy(update={"version": len(run.plans) + 1})
        problems = validate(plan, state)
        if problems:
            raise RuntimeError(f"{planner.name} made an impossible plan: {problems}")
        if on_replan:
            on_replan(state, plan)
        sim.apply_plan(plan)
        run.plans.append(plan)
        run.replanned_at.append(sim.now)

    while not sim.finished:
        now, state = sim.now, tracker.state
        # One minute of grace, so that a repair that is on time does not count as overdue.
        checks = [
            expected_up(m, now) + 1 for m in state.machines.values() if m.down_since is not None
        ]
        if rush:
            checks.append(rush[0].release)
        next_check = min(checks, default=1e7)
        event = sim.run_to_next(
            lambda e: e.type in (EventType.MACHINE_DOWN, EventType.MACHINE_UP), next_check
        )
        if event is None and not sim.finished:
            sim.run_until(next_check)
            if rush and rush[0].release <= sim.now:
                sim.add_order(rush.pop(0))
        if not sim.finished:
            # Take in everything else that happens at this minute, such as a second failure.
            while sim.env.peek() <= sim.now:
                sim.env.step()
            replan()
    run.kpis = calculate_kpis(sim.events, [*case.orders, *case.rush_orders])
    return run
