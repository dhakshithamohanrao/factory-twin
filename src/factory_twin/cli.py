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


def bench(args: argparse.Namespace) -> None:
    from factory_twin.bench.report import (
        DEV_SEEDS,
        TEST_SEEDS,
        overview,
        run_benchmark,
        table,
        update_readme,
        write_results,
    )
    from factory_twin.bench.scenario import load_scenario

    seeds = TEST_SEEDS if args.final else DEV_SEEDS
    titles = {s: load_scenario(s, args.configs)[0].title for s in args.scenarios}
    counts = {s: args.main_sets if s == "S1" else args.sets for s in args.scenarios}
    jobs = [(s, seed) for s, n in counts.items() for seed in seeds[:n]]
    rows = run_benchmark(jobs, args.configs, args.parallel)
    summary = write_results(rows, args.out, titles)
    print(overview(summary, titles))
    if args.readme:
        update_readme(args.readme, {"S1": table(summary, "S1"), "all": overview(summary, titles)})


def demo(args: argparse.Namespace) -> None:
    from factory_twin.bench.runner import build_case, make_planner, run_case
    from factory_twin.bench.scenario import load_scenario
    from factory_twin.viz.gantt import save_gantt
    from factory_twin.viz.replay import save_replay

    scenario, factory = load_scenario(args.scenario, args.configs)
    print(f"{scenario.name}: {scenario.title} (order set {args.seed})")
    case = build_case(scenario, factory, args.seed)
    runs = []
    for title, name in (("Wait for the repair", "wait"), ("Replan with CP-SAT", args.planner)):
        run = run_case(case, make_planner(name, case))
        k = run.kpis
        print(f"{title}: average delay {k.average_delay:.0f} min, worst {k.worst_delay:.0f} min, "
              f"{k.on_time_share:.0%} on time, {k.moved_steps} steps moved")  # fmt: skip
        runs.append((title, run))
    save_gantt(
        [(title, run.events, [*case.orders, *case.rush_orders]) for title, run in runs],
        args.out / "before-after.png",
    )
    if not args.no_animation:
        save_replay(runs, args.out / "replan.gif")
    print(f"Charts are in {args.out}")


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

    ben = commands.add_parser("bench", help="compare all planners on the scenarios")
    ben.add_argument("--scenarios", nargs="+", default=[f"S{i}" for i in range(1, 9)])
    ben.add_argument("--main-sets", type=int, default=20, help="order sets for S1")
    ben.add_argument("--sets", type=int, default=10, help="order sets for the other scenarios")
    ben.add_argument("--final", action="store_true", help="use the held-out test order sets")
    ben.add_argument("--parallel", type=int, default=2, help="shifts at the same time")
    ben.add_argument("--configs", type=Path, default=Path("configs"))
    ben.add_argument("--out", type=Path, default=Path("experiments/results/dev"))
    ben.add_argument("--readme", type=Path, help="also update the tables in this file")
    ben.set_defaults(run=bench)

    dem = commands.add_parser("demo", help="show one scenario with and without replanning")
    dem.add_argument("--scenario", default="S1")
    dem.add_argument("--seed", type=int, default=1000)
    dem.add_argument("--planner", choices=("cpsat", "cpsat-worst"), default="cpsat")
    dem.add_argument("--no-animation", action="store_true")
    dem.add_argument("--configs", type=Path, default=Path("configs"))
    dem.add_argument("--out", type=Path, default=Path("runs/demo"))
    dem.set_defaults(run=demo)

    args = parser.parse_args()
    args.run(args)


if __name__ == "__main__":
    main()
