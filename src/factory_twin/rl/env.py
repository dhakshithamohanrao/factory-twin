"""The Gymnasium environment, and the training situations."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import gymnasium as gym
import numpy as np
from numpy.typing import NDArray

from factory_twin.bench.runner import build_case, run_case
from factory_twin.bench.scenario import OutageSpec, Scenario
from factory_twin.config import FactoryConfig
from factory_twin.domain.models import FactoryState, MachineStatus
from factory_twin.planners.cpsat import SolverSettings
from factory_twin.planners.problem import Problem, build_problem, ceil
from factory_twin.planners.rules import WaitForRepair
from factory_twin.rl.dispatcher import OBSERVATION, SLOTS, Array, Dispatcher
from factory_twin.sim.engine import FactorySim
from factory_twin.sim.randomness import stream
from factory_twin.twin.state import StateTracker

TRAIN_SEEDS = range(100_000, 200_000)
"""Never overlaps with the development or test order sets."""


def make_situation(factory: FactoryConfig, seed: int, level: str) -> FactoryState:
    """A factory at the moment in which it needs a new plan.

    tiny: four orders, no failure. failure: 12 orders, one machine fails. varied: also the
    number of orders and the slack differ.
    """
    rng = stream(seed, "situation")
    mix = factory.orders
    outages: tuple[OutageSpec, ...] = ()
    if level == "tiny":
        mix = mix.model_copy(update={"count": 4, "slack": 0})
    else:
        if level == "varied":
            count, slack = int(rng.integers(8, 17)), float(rng.choice([15, 30, 60, 60, 90]))
            mix = mix.model_copy(update={"count": count, "slack": slack})
        machine = str(rng.choice(["M1", "M2", "M3", "M3", "M3", "M4", "M5", "M6"]))
        announced = float(rng.choice([60, 120, 180, 240, 240, 300]))
        start = float(rng.integers(60, 200))
        actual = announced * float(rng.lognormal(0, 0.4)) if level == "varied" else announced
        outages = (OutageSpec(machine=machine, start=start, duration=actual, estimate=announced),)
    scenario = Scenario(name="training", title="", tests="", outages=outages)
    case = build_case(
        scenario,
        factory.model_copy(update={"orders": mix}),
        seed,
        SolverSettings(seconds=0.6, workers=4),
    )
    states: list[FactoryState] = []
    if not outages:
        return StateTracker.replay(FactorySim(case.machines, case.orders).events).state
    run_case(case, WaitForRepair(), on_replan=lambda state, plan: states.append(state))
    # Later moments are the repair itself, or a repair that takes longer than announced.
    return states[int(rng.integers(len(states)))] if level == "varied" else states[0]


def load_situations(
    factory: FactoryConfig, level: str, count: int, cache: Path, parallel: int = 4
) -> list[FactoryState]:
    """Make the situations once and keep them in a file."""
    path = cache / f"{level}-{count}.jsonl"
    if not path.exists():
        offset = {"tiny": 0, "failure": 20_000, "varied": 40_000}[level]
        seeds = TRAIN_SEEDS[offset : offset + count]
        with ThreadPoolExecutor(parallel) as pool:
            states = list(pool.map(lambda s: make_situation(factory, s, level), seeds))
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("".join(s.model_dump_json() + "\n" for s in states), encoding="utf-8")
    lines = path.read_text(encoding="utf-8").splitlines()
    return [FactoryState.model_validate_json(line) for line in lines]


@dataclass(frozen=True)
class Situation:
    problem: Problem
    down: tuple[str, ...]


def prepare(states: Iterable[FactoryState]) -> list[Situation]:
    """What the environments need. All of them can share one list."""
    return [
        Situation(
            build_problem(s),
            tuple(m for m, x in s.machines.items() if x.status is MachineStatus.DOWN),
        )
        for s in states
    ]


class SchedulingEnv(gym.Env[Array, np.int64]):
    metadata = {"render_modes": []}  # noqa: RUF012

    def __init__(self, situations: Sequence[Situation], repair_sigma: float = 0.4) -> None:
        self.observation_space = gym.spaces.Box(-10, 10, (OBSERVATION,), np.float32)
        self.action_space = gym.spaces.Discrete(SLOTS + 1)
        self._situations = situations
        self._sigma = repair_sigma
        self.game: Dispatcher

    def reset(
        self, *, seed: int | None = None, options: dict[str, Any] | None = None
    ) -> tuple[Array, dict[str, Any]]:
        super().reset(seed=seed)
        situation = self._situations[int(self.np_random.integers(len(self._situations)))]
        problem, true_free = situation.problem, {}
        for machine_id in situation.down:
            rest = problem.machine_free[machine_id] - problem.now
            factor = float(self.np_random.lognormal(0, self._sigma)) if self._sigma else 1.0
            true_free[machine_id] = problem.now + ceil(rest * factor)
        self.game = Dispatcher(problem, true_free)
        return self.game.observation(), {}

    def step(self, action: np.int64) -> tuple[Array, float, bool, bool, dict[str, Any]]:
        reward = self.game.step(int(action))
        return self.game.observation(), reward, self.game.done, False, {}

    def action_masks(self) -> NDArray[np.bool_]:
        return self.game.mask()
