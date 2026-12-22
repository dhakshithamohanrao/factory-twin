"""Trains one policy per seed with MaskablePPO, from easy to hard situations."""

from __future__ import annotations

import json
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass
from functools import partial
from pathlib import Path
from typing import Any

import mlflow
import numpy as np
import torch
from sb3_contrib import MaskablePPO
from stable_baselines3.common.callbacks import BaseCallback
from stable_baselines3.common.monitor import Monitor
from stable_baselines3.common.vec_env import DummyVecEnv

from factory_twin.config import FactoryConfig
from factory_twin.domain.models import FactoryState
from factory_twin.planners.problem import Problem, build_problem, schedule, tardiness
from factory_twin.planners.rules import RULES, dispatch
from factory_twin.rl.dispatcher import Dispatcher
from factory_twin.rl.env import SchedulingEnv, load_situations
from factory_twin.rl.network import Scorer, ScorerPolicy
from factory_twin.rl.policy import Policy

VALIDATION = 100
"""The last situations of each file. They are for the learning curves, never for training."""


@dataclass(frozen=True)
class Settings:
    situations: int = 1500
    steps: tuple[tuple[str, int], ...] = (
        ("tiny", 100_000),
        ("failure", 400_000),
        ("varied", 500_000),
    )
    envs: int = 16
    rollout: int = 256
    batch: int = 512
    epochs: int = 6
    learning_rate: float = 3e-4
    gamma: float = 1.0
    entropy: float = 0.01
    width: int = 64
    value_width: int = 128
    evaluate_every: int = 50_000


def export(model: MaskablePPO) -> Policy:
    scorer = model.policy.mlp_extractor
    assert isinstance(scorer, Scorer)
    return scorer.export()


def weighted_delay(problem: Problem, sequences: dict[str, list[str]]) -> float:
    late = tardiness(problem, schedule(problem, sequences))
    return sum(problem.orders[o].priority * t for o, t in late.items()) / len(problem.orders)


def play(problem: Problem, choose: Callable[[Dispatcher], int]) -> float:
    game = Dispatcher(problem)
    while not game.done:
        game.step(choose(game))
    return weighted_delay(problem, game.sequences)


def policy_delay(policy: Policy, problems: Sequence[Problem]) -> float:
    """Mean over the situations of the priority-weighted delay per order, in minutes."""

    def choose(game: Dispatcher) -> int:
        return int(np.argmax(np.where(game.mask(), policy.scores(game.observation()), -np.inf)))

    return float(np.mean([play(p, choose) for p in problems]))


def reference_delays(problems: Sequence[Problem]) -> dict[str, float]:
    """A random policy and the three rules, in the same situations."""
    rng = np.random.default_rng(0)
    result = {
        "random": np.mean(
            [play(p, lambda g: int(rng.choice(np.flatnonzero(g.mask())))) for p in problems]
        )
    }
    for name, rule in RULES.items():
        result[name] = np.mean([weighted_delay(p, dispatch(p, rule)) for p in problems])
    return {k: float(v) for k, v in result.items()}


class Curve(BaseCallback):
    def __init__(self, problems: Sequence[Problem], every: int, level: str) -> None:
        super().__init__()
        self.problems, self.every, self.level = problems, every, level
        self.points: list[dict[str, Any]] = []
        self._next = 0

    def _on_step(self) -> bool:
        return True

    def _on_rollout_start(self) -> None:
        if self.num_timesteps >= self._next:
            self.measure()
            self._next = self.num_timesteps + self.every

    def _on_training_end(self) -> None:
        self.measure()

    def measure(self) -> None:
        delay = policy_delay(export(self.model), self.problems)  # type: ignore[arg-type]
        self.points.append({"steps": self.num_timesteps, "delay": delay, "level": self.level})
        mlflow.log_metric("validation_delay", delay, step=self.num_timesteps)


def make_env(states: Sequence[FactoryState]) -> Monitor:
    return Monitor(SchedulingEnv(states))


def train(
    factory: FactoryConfig, seed: int, folder: Path, cache: Path, settings: Settings
) -> dict[str, Any]:
    """Saves policy-<seed>.npz and curve-<seed>.json. The last policy counts, not the best one."""
    torch.set_num_threads(1)
    levels: dict[str, list[FactoryState]] = {
        level: load_situations(factory, level, settings.situations, cache)
        for level, _ in settings.steps
    }
    problems = [build_problem(s) for s in levels["failure"][-VALIDATION:]]
    folder.mkdir(parents=True, exist_ok=True)
    mlflow.set_tracking_uri(f"sqlite:///{(cache / 'mlflow.db').as_posix()}")
    mlflow.set_experiment("rl-dispatching")
    model: MaskablePPO | None = None
    points: list[dict[str, Any]] = []
    with mlflow.start_run(run_name=f"seed-{seed}"):
        mlflow.log_params({**asdict(settings), "seed": seed})
        for level, steps in settings.steps:
            make = partial(make_env, levels[level][:-VALIDATION])
            envs = DummyVecEnv([make] * settings.envs)
            if model is None:
                model = MaskablePPO(
                    ScorerPolicy,
                    envs,
                    n_steps=settings.rollout,
                    batch_size=settings.batch,
                    n_epochs=settings.epochs,
                    learning_rate=settings.learning_rate,
                    gamma=settings.gamma,
                    ent_coef=settings.entropy,
                    policy_kwargs={"width": settings.width, "value_width": settings.value_width},
                    seed=seed,
                    device="cpu",
                )
            else:
                envs.seed(seed)
                model.set_env(envs)
            curve = Curve(problems, settings.evaluate_every, level)
            model.learn(steps, callback=curve, reset_num_timesteps=False)
            points += curve.points
            last = curve.points[-1]
            print(f"seed {seed}, {level}: {last['delay']:.1f} at {last['steps']}", flush=True)
        assert model is not None
        export(model).save(folder / f"policy-{seed}.npz")
    result = {
        "seed": seed,
        "settings": asdict(settings),
        "references": reference_delays(problems),
        "points": points,
    }
    text = json.dumps(result, indent=1) + "\n"
    (folder / f"curve-{seed}.json").write_text(text, encoding="utf-8", newline="\n")
    return result
