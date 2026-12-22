"""The "real" factory: runs in its own time, sends events and accepts commands.

It never tells anyone how long a repair really takes.
"""

from __future__ import annotations

import logging
import math
import queue
import threading
import time
import uuid

from factory_twin.bench.runner import build_case
from factory_twin.bench.scenario import Scenario
from factory_twin.bus import COMMANDS, EVENTS, HEARTBEAT, Bus, Message
from factory_twin.config import FactoryConfig
from factory_twin.domain.models import Event, Plan
from factory_twin.planners.cpsat import SolverSettings
from factory_twin.sim.engine import FactorySim, PlanRejected
from factory_twin.sim.randomness import Outage, stream

log = logging.getLogger(__name__)
REPAIR_SPREAD = 0.3
"""How far real repair times lie from the announced ones."""
DECISION_SPEED = 0.1
"""Factory minutes per second while a decision is open. The demo runs faster than real time, and
without this, a few seconds of reading would cost half an hour of production."""


class Emulator:
    def __init__(
        self,
        factory: FactoryConfig,
        bus: Bus,
        *,
        seed: int = 1000,
        speed: float = 1.0,
        settings: SolverSettings | None = None,
    ) -> None:
        """`speed` is factory minutes per real second."""
        self.factory = factory
        self.bus = bus
        self.speed = speed
        self._settings = settings or SolverSettings(seconds=4)
        self._commands: queue.Queue[Message] = queue.Queue()
        self._stop = threading.Event()
        self._breakdowns = 0
        self.start_shift(seed)
        bus.subscribe(COMMANDS, self._commands.put)

    def start_shift(self, seed: int) -> None:
        quiet = Scenario(name="live", title="Live shift", tests="")
        case = build_case(quiet, self.factory, seed, self._settings)
        self.seed = seed
        self.slow = False
        self.run_id = uuid.uuid4().hex[:12]
        self.sim = FactorySim(
            case.machines,
            case.orders,
            seed=seed,
            processing_variation=self.factory.processing_variation,
            resume_interrupted=self.factory.resume_interrupted,
            on_event=self._send,
        )
        self.sim.apply_plan(case.first_plan)
        self.heartbeat()

    def _send(self, event: Event) -> None:
        self.bus.publish(EVENTS, {"run": self.run_id, "event": event.model_dump(mode="json")})

    def heartbeat(self) -> None:
        self.bus.publish(
            HEARTBEAT, {"run": self.run_id, "last_id": len(self.sim.events), "now": self.sim.now}
        )

    def advance(self, minutes: float) -> None:
        """Handle waiting commands, then let the factory work for some minutes."""
        while True:
            try:
                command = self._commands.get_nowait()
            except queue.Empty:
                break
            try:
                self.handle(command)
            except (PlanRejected, ValueError, KeyError) as error:
                log.warning("command %s refused: %s", command.get("type"), error)
        if not self.sim.finished:
            self.sim.run_until(self.sim.now + minutes)

    def handle(self, command: Message) -> None:
        match command["type"]:
            case "reset":
                self.start_shift(int(command.get("seed", self.seed + 1)))
            case _ if command.get("run") != self.run_id:
                log.info("ignored a command for an earlier shift")
            case "plan":
                self.sim.apply_plan(Plan.model_validate(command["plan"]))
            case "break":
                self._break(str(command["machine"]), float(command["estimate"]))
            case "pace":
                self.slow = bool(command["slow"])
            case "resend":
                first, last = int(command["first"]), int(command["last"])
                for event in self.sim.events[max(first, 1) - 1 : last]:
                    self._send(event)
            case other:
                raise ValueError(f"unknown command {other}")

    def _break(self, machine: str, estimate: float) -> None:
        if machine not in self.sim.machines:
            raise ValueError(f"unknown machine {machine}")
        self._breakdowns += 1
        rng = stream(self.seed, "live repair", machine, str(self._breakdowns))
        duration = float(rng.lognormal(math.log(estimate), REPAIR_SPREAD))
        self.sim.break_machine(
            Outage(machine=machine, start=self.sim.now, duration=duration, estimate=estimate)
        )

    def run(self, tick: float = 0.25) -> None:
        """Keep the factory going until `stop` is called."""
        last = time.monotonic()
        while not self._stop.wait(tick):
            now = time.monotonic()
            speed = min(self.speed, DECISION_SPEED) if self.slow else self.speed
            self.advance((now - last) * speed)
            self.heartbeat()
            last = now

    def stop(self) -> None:
        self._stop.set()
