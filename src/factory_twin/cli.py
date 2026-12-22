"""Command line: factory-twin <command>."""

from __future__ import annotations

import argparse
from pathlib import Path

from factory_twin.config import draw_orders, load_factory
from factory_twin.planners.rules import RULES, Dispatching
from factory_twin.sim.engine import FactorySim
from factory_twin.sim.kpis import calculate_kpis
from factory_twin.sim.log import write_log
from factory_twin.sim.randomness import draw_outages
from factory_twin.twin.state import StateTracker


def simulate(args: argparse.Namespace) -> None:
    from factory_twin.viz.gantt import save_gantt

    factory = load_factory(args.factory)
    orders = draw_orders(factory.orders, args.seed)
    planner = Dispatching(args.rule)

    # First plan the shift without failures, and promise that finish time plus some slack.
    draft = FactorySim(factory.machines, orders)
    first = planner.plan(StateTracker.replay(draft.events).state)
    finish = {a.order_id: a.end for a in first.assignments}  # later steps replace earlier ones
    orders = [o.model_copy(update={"due": finish[o.id] + factory.orders.slack}) for o in orders]

    outages = [] if args.no_failures else draw_outages(args.seed, factory.failures, 10_000)
    sim = FactorySim(
        factory.machines,
        orders,
        seed=args.seed,
        outages=outages,
        processing_variation=factory.processing_variation,
        resume_interrupted=factory.resume_interrupted,
    )
    sim.apply_plan(first)
    sim.run()

    write_log(sim.events, args.out / "events.jsonl")
    save_gantt([(f"{factory.name} factory, seed {args.seed}", sim.events, orders)],
               args.out / "gantt.png")  # fmt: skip
    kpis = calculate_kpis(sim.events, orders)
    print(f"Average delay {kpis.average_delay:.0f} min, worst {kpis.worst_delay:.0f} min, "
          f"on time {kpis.on_time_share:.0%}")  # fmt: skip
    print("Use of machines: " + ", ".join(f"{m} {u:.0%}" for m, u in kpis.utilization.items()))
    print(f"Event log and Gantt chart are in {args.out}")


def main() -> None:
    parser = argparse.ArgumentParser(prog="factory-twin", description=__doc__)
    commands = parser.add_subparsers(required=True)

    sim = commands.add_parser("simulate", help="run one shift and draw its Gantt chart")
    sim.add_argument("--factory", type=Path, default=Path("configs/reference.yaml"))
    sim.add_argument("--seed", type=int, default=1)
    sim.add_argument("--rule", choices=RULES, default="fifo")
    sim.add_argument("--no-failures", action="store_true")
    sim.add_argument("--out", type=Path, default=Path("runs/simulate"))
    sim.set_defaults(run=simulate)

    args = parser.parse_args()
    args.run(args)


if __name__ == "__main__":
    main()
