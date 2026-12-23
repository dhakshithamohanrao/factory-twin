"""Command line: factory-twin <command>."""

from __future__ import annotations

import argparse
import json
import os
import threading
import time
from pathlib import Path
from typing import TYPE_CHECKING

from factory_twin.config import draw_orders, load_factory
from factory_twin.planners.rules import RULES, Dispatching
from factory_twin.sim.engine import FactorySim
from factory_twin.sim.kpis import calculate_kpis
from factory_twin.sim.log import write_log
from factory_twin.sim.randomness import draw_outages
from factory_twin.twin.state import StateTracker

if TYPE_CHECKING:
    from factory_twin.bus import Bus
    from factory_twin.emulator.service import Emulator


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
        merge,
        overview,
        read_rows,
        run_benchmark,
        table,
        update_readme,
        write_results,
    )
    from factory_twin.bench.runner import PLANNERS
    from factory_twin.bench.scenario import load_scenario

    seeds = TEST_SEEDS if args.final else DEV_SEEDS
    titles = {s: load_scenario(s, args.configs)[0].title for s in args.scenarios}
    counts = {s: args.main_sets if s == "S1" else args.sets for s in args.scenarios}
    jobs = [(s, seed) for s, n in counts.items() for seed in seeds[:n]]
    rows = run_benchmark(jobs, args.configs, args.parallel, args.resume, args.planners or PLANNERS)
    if args.add:
        rows = merge(read_rows(args.out / "runs.csv"), rows)
        names = sorted({r["scenario"] for r in rows})
        titles = {s: load_scenario(s, args.configs)[0].title for s in names}
    summary = write_results(rows, args.out, titles)
    print(overview(summary, titles))
    if args.readme:
        update_readme(args.readme, {"S1": table(summary, "S1"), "all": overview(summary, titles)})


def results(args: argparse.Namespace) -> None:
    from factory_twin.bench.final import blocks, draw_main_scenario
    from factory_twin.bench.report import read_rows, update_readme
    from factory_twin.bench.scenario import load_scenario

    rows = read_rows(args.data / "runs.csv")
    names = sorted({r["scenario"] for r in rows})
    titles = {s: load_scenario(s, args.configs)[0].title for s in names}
    texts = blocks(rows, titles)
    for page in args.pages:
        update_readme(page, texts)
    draw_main_scenario(rows, args.chart)
    print(texts["rules"] + "\n\n" + texts["failed"])


def uncertainty(args: argparse.Namespace) -> None:
    from factory_twin.bench.report import DEV_SEEDS
    from factory_twin.bench.uncertainty import run_study

    seeds = DEV_SEEDS[args.skip : args.skip + args.sets]
    print(run_study(seeds, args.configs, args.out, args.draws, args.parallel, args.resume))


def train(args: argparse.Namespace) -> None:
    from factory_twin.bench.scenario import load_scenario
    from factory_twin.rl.results import POLICIES
    from factory_twin.rl.train import Settings
    from factory_twin.rl.train import train as train_seed

    factory = load_scenario("S1", args.configs)[1]
    for seed in args.seeds:
        train_seed(factory, seed, args.out or POLICIES, args.cache, Settings())


def _model_options(args: argparse.Namespace) -> dict[str, object]:
    """use_mmap reads the model from the disk instead of copying it into memory."""
    return {"num_gpu": 0, "use_mmap": True} if args.processor_only else {}


def agent_eval(args: argparse.Namespace) -> None:
    from factory_twin.agent.evaluate import evaluate
    from factory_twin.agent.model import OllamaModel

    model = OllamaModel(args.model, args.ollama, **_model_options(args))
    result = evaluate(
        model, args.cases, args.configs, args.out, not args.only_reading, args.model_explains
    )
    print(json.dumps(result["summary"], indent=1))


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


def _serve(args: argparse.Namespace, bus: Bus) -> None:
    """Run the twin and its web page until Ctrl+C."""
    import uvicorn

    from factory_twin.api.app import create_app
    from factory_twin.twin.service import TwinService
    from factory_twin.twin.store import Store

    twin = TwinService(bus, Store(args.database), passports=args.passports)
    threading.Thread(target=twin.run, daemon=True).start()
    assistant = None
    if args.model:
        from factory_twin.agent.assistant import Assistant
        from factory_twin.agent.model import OllamaModel

        model = OllamaModel(args.model, args.ollama, **_model_options(args))
        assistant = Assistant(twin, model, traces=Path("runs/traces"))
    app = create_app(twin, args.dashboard, assistant)
    print(f"Open http://localhost:{args.port}", flush=True)
    uvicorn.run(app, host=args.host, port=args.port, log_level="warning")
    twin.stop()


def _emulator(args: argparse.Namespace, bus: Bus) -> Emulator:
    from factory_twin.emulator.service import Emulator

    return Emulator(load_factory(args.factory), bus, seed=args.seed, speed=args.speed)


def twin_service(args: argparse.Namespace) -> None:
    from factory_twin.bus import MqttBus

    _serve(args, MqttBus(args.broker, args.broker_port, "twin"))


def emulator_service(args: argparse.Namespace) -> None:
    from factory_twin.bus import MqttBus

    print("The factory is running", flush=True)
    _emulator(args, MqttBus(args.broker, args.broker_port, "factory")).run()


def live(args: argparse.Namespace) -> None:
    """Both services in one process, for a computer without Docker."""
    from factory_twin.bus import MemoryBus

    bus = MemoryBus()

    def factory() -> None:
        time.sleep(2)  # the twin has to listen first
        _emulator(args, bus).run()

    threading.Thread(target=factory, daemon=True).start()
    _serve(args, bus)


def passports(args: argparse.Namespace) -> None:
    from factory_twin.passports.build import write_all

    write_all(args.out)
    print(f"Passports are in {args.out}")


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
    ben.add_argument("--scenarios", nargs="+", default=[f"S{i}" for i in range(1, 10)])
    ben.add_argument("--main-sets", type=int, default=20, help="order sets for S1")
    ben.add_argument("--sets", type=int, default=10, help="order sets for the other scenarios")
    ben.add_argument("--final", action="store_true", help="use the held-out test order sets")
    ben.add_argument("--parallel", type=int, default=2, help="shifts at the same time")
    ben.add_argument("--configs", type=Path, default=Path("configs"))
    ben.add_argument("--out", type=Path, default=Path("experiments/results/dev"))
    ben.add_argument("--planners", nargs="+", help="default: all")
    ben.add_argument("--add", action="store_true", help="add to the results in --out")
    ben.add_argument("--readme", type=Path, help="also update the tables in this file")
    ben.add_argument("--resume", type=Path, help="keep finished shifts here and continue")
    ben.set_defaults(run=bench)

    res = commands.add_parser("results", help="write all tables and the chart from the benchmark")
    res.add_argument("--data", type=Path, default=Path("experiments/results/final"))
    res.add_argument("--configs", type=Path, default=Path("configs"))
    res.add_argument(
        "--pages",
        type=Path,
        nargs="+",
        default=[Path("README.md"), Path("README.de.md"), Path("docs/results.md")],
    )
    res.add_argument("--chart", type=Path, default=Path("docs/images/results.png"))
    res.set_defaults(run=results)

    unc = commands.add_parser("uncertainty", help="compare basic and robust planning")
    unc.add_argument("--sets", type=int, default=20)
    unc.add_argument("--skip", type=int, default=0, help="start with a later order set")
    unc.add_argument("--draws", type=int, default=200, help="true repair times per order set")
    unc.add_argument("--parallel", type=int, default=2)
    unc.add_argument("--configs", type=Path, default=Path("configs"))
    unc.add_argument("--out", type=Path, default=Path("experiments/results/dev"))
    unc.add_argument("--resume", type=Path, help="keep finished order sets here and continue")
    unc.set_defaults(run=uncertainty)

    tra = commands.add_parser("train", help="train the learning planner (needs --group rl)")
    tra.add_argument("--seeds", type=int, nargs="+", default=[0, 1, 2, 3, 4])
    tra.add_argument("--configs", type=Path, default=Path("configs"))
    tra.add_argument("--cache", type=Path, default=Path("runs/rl"))
    tra.add_argument("--out", type=Path, help="default: the policies inside the package")
    tra.set_defaults(run=train)

    dem = commands.add_parser("demo", help="show one scenario with and without replanning")
    dem.add_argument("--scenario", default="S1")
    dem.add_argument("--seed", type=int, default=1011)
    dem.add_argument("--planner", choices=("cpsat", "cpsat-worst"), default="cpsat")
    dem.add_argument("--no-animation", action="store_true")
    dem.add_argument("--configs", type=Path, default=Path("configs"))
    dem.add_argument("--out", type=Path, default=Path("runs/demo"))
    dem.set_defaults(run=demo)

    pas = commands.add_parser("passports", help="write the machine passports again")
    pas.add_argument("--out", type=Path, default=Path("passports"))
    pas.set_defaults(run=passports)

    age = commands.add_parser("agent-eval", help="test the agent with a local model")
    age.add_argument("--model", required=True, help="name of an Ollama model")
    age.add_argument("--ollama", default=os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434"))
    age.add_argument("--cases", type=Path, default=Path("experiments/agent/cases.yaml"))
    age.add_argument("--configs", type=Path, default=Path("configs"))
    age.add_argument("--out", type=Path, default=Path("experiments/agent/results"))
    age.add_argument("--model-explains", action="store_true", help="the model explains the result")
    age.add_argument("--only-reading", action="store_true", help="skip the full workflow")
    age.add_argument("--processor-only", action="store_true", help="do not use the graphics card")
    age.set_defaults(run=agent_eval)

    broker = argparse.ArgumentParser(add_help=False)
    broker.add_argument("--broker", default=os.environ.get("MQTT_HOST", "localhost"))
    broker.add_argument("--broker-port", type=int, default=1883)
    web = argparse.ArgumentParser(add_help=False)
    web.add_argument("--host", default="127.0.0.1")
    web.add_argument("--port", type=int, default=8000)
    web.add_argument("--database", default=os.environ.get("DATABASE_URL", "sqlite://"))
    web.add_argument("--passports", type=Path, default=Path("passports/reference"))
    web.add_argument("--dashboard", type=Path, default=Path("dashboard/dist"))
    web.add_argument(
        "--model",
        default=os.environ.get("AGENT_MODEL"),
        help="local Ollama model for requests in words. Without it, there is no request box",
    )
    web.add_argument("--processor-only", action="store_true", help="do not use the graphics card")
    web.add_argument("--ollama", default=os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434"))
    plant = argparse.ArgumentParser(add_help=False)
    plant.add_argument("--factory", type=Path, default=Path("configs/reference.yaml"))
    plant.add_argument("--seed", type=int, default=1000)
    plant.add_argument("--speed", type=float, default=2.0, help="factory minutes per second")

    commands.add_parser(
        "live", parents=[web, plant], help="factory, twin and dashboard in one process"
    ).set_defaults(run=live)
    commands.add_parser(
        "emulator", parents=[broker, plant], help="only the factory, connected over MQTT"
    ).set_defaults(run=emulator_service)
    commands.add_parser(
        "twin", parents=[broker, web], help="only the twin and dashboard, connected over MQTT"
    ).set_defaults(run=twin_service)

    args = parser.parse_args()
    args.run(args)


if __name__ == "__main__":
    main()
