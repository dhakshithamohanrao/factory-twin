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
from factory_twin.planners.problem import Problem, schedule, tardiness
from factory_twin.planners.rules import RULES, dispatch
from factory_twin.rl.dispatcher import Dispatcher
from factory_twin.rl.env import SchedulingEnv, Situation, load_situations, prepare
from factory_twin.rl.network import Scorer, ScorerPolicy
from factory_twin.rl.policy import Policy

VALIDATION = 100
"""The last situations of each file. They are for the learning curves, never for training."""


@dataclass(frozen=True)
class Settings:
    situations: int = 1500
    steps: tuple[tuple[str, int], ...] = (
        ("tiny", 100_000),
        ("failure", 1_400_000),
        ("varied", 1_500_000),
    )
    long_repair: int = 180
    """Situations with at least this many minutes of repair left come up `extra` more times."""
    extra: int = 2
    envs: int = 16
    rollout: int = 256
    batch: int = 512
    epochs: int = 6
    learning_rate: float = 5e-4
    """Falls to a twentieth of this during the training, and the entropy bonus with it."""
    gamma: float = 1.0
    entropy: float = 0.01
    width: int = 64
    value_width: int = 128
    evaluate_every: int = 100_000

    def left(self, done: int) -> float:
        return max(0.05, 1 - done / sum(n for _, n in self.steps))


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
    """A random policy, the four rules, in the same situations."""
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
    """Measures the policy now and then, and saves the training so that it can continue."""

    def __init__(
        self,
        problems: Sequence[Problem],
        settings: Settings,
        level: str,
        save: Callable[[list[dict[str, Any]]], None],
    ) -> None:
        super().__init__()
        self.save = save
        self.problems, self.settings, self.level = problems, settings, level
        self.points: list[dict[str, Any]] = []
        self._next = 0

    def _on_step(self) -> bool:
        return True

    def _on_rollout_start(self) -> None:
        self.model.ent_coef = self.settings.entropy * self.settings.left(self.num_timesteps)  # type: ignore[attr-defined]
        if self.num_timesteps >= self._next:
            self.measure()
            self._next = self.num_timesteps + self.settings.evaluate_every

    def _on_training_end(self) -> None:
        self.measure()

    def measure(self) -> None:
        delay = policy_delay(export(self.model), self.problems)  # type: ignore[arg-type]
        self.points.append({"steps": self.num_timesteps, "delay": delay, "level": self.level})
        mlflow.log_metric("validation_delay", delay, step=self.num_timesteps)
        self.save(self.points)


def longest_repair(situation: Situation) -> int:
    problem = situation.problem
    return max((problem.machine_free[m] - problem.now for m in situation.down), default=0)


def make_env(situations: Sequence[Situation]) -> Monitor:
    return Monitor(SchedulingEnv(situations))


def train(
    factory: FactoryConfig, seed: int, folder: Path, cache: Path, settings: Settings
) -> dict[str, Any]:
    """Saves policy-<seed>.npz and curve-<seed>.json. The last policy counts, not the best one.

    After a crash, the same command continues from the last measurement. The situations then come
    in another order than without the crash, so `continued_at` is noted in the curve file.
    """
    torch.set_num_threads(1)
    levels = {
        level: prepare(load_situations(factory, level, settings.situations, cache))
        for level, _ in settings.steps
    }
    problems = [s.problem for s in levels["failure"][-VALIDATION:]]
    folder.mkdir(parents=True, exist_ok=True)
    mlflow.set_tracking_uri(f"sqlite:///{(cache / 'mlflow.db').as_posix()}")
    mlflow.set_experiment("rl-dispatching")
    model: MaskablePPO | None = None

    def progress() -> int:
        return model.num_timesteps if model is not None else 0

    points: list[dict[str, Any]] = []
    continued_at: list[int] = []
    saved, notes = folder / f"unfinished-{seed}.zip", folder / f"unfinished-{seed}.json"

    def rate(_: float) -> float:
        return settings.learning_rate * settings.left(progress())

    def save(new: list[dict[str, Any]]) -> None:
        assert model is not None
        part = folder / f"part-{seed}.zip"
        model.save(part, exclude=["learning_rate", "lr_schedule"])  # they refer to the model
        text = json.dumps({"points": points + new, "continued_at": continued_at})
        notes.write_text(text, encoding="utf-8")
        part.replace(saved)

    if saved.exists():
        model = MaskablePPO.load(saved, device="cpu")
        model.learning_rate = rate
        model._setup_lr_schedule()
        old = json.loads(notes.read_text(encoding="utf-8"))
        points = [p for p in old["points"] if p["steps"] <= model.num_timesteps]
        continued_at = [*old["continued_at"], model.num_timesteps]
        print(f"seed {seed}: continues at {model.num_timesteps}", flush=True)
    end = 0
    with mlflow.start_run(run_name=f"seed-{seed}"):
        mlflow.log_params({**asdict(settings), "seed": seed})
        for level, steps in settings.steps:
            end += steps
            if progress() >= end:
                continue
            situations = levels[level][:-VALIDATION]
            hard = [s for s in situations if longest_repair(s) >= settings.long_repair]
            make = partial(make_env, [*situations, *hard * settings.extra])
            envs = DummyVecEnv([make] * settings.envs)
            if model is None:
                model = MaskablePPO(
                    ScorerPolicy,
                    envs,
                    n_steps=settings.rollout,
                    batch_size=settings.batch,
                    n_epochs=settings.epochs,
                    learning_rate=rate,
                    gamma=settings.gamma,
                    ent_coef=settings.entropy,
                    policy_kwargs={"width": settings.width, "value_width": settings.value_width},
                    seed=seed,
                    device="cpu",
                )
            else:
                envs.seed(seed + (progress() if continued_at else 0))
                model.set_env(envs)
            curve = Curve(problems, settings, level, save)
            model.learn(
                end - progress() if continued_at else steps,
                callback=curve,
                reset_num_timesteps=False,
            )
            points += curve.points
            last = curve.points[-1]
            print(f"seed {seed}, {level}: {last['delay']:.1f} at {last['steps']}", flush=True)
        assert model is not None
        export(model).save(folder / f"policy-{seed}.npz")
    result = {
        "seed": seed,
        "settings": asdict(settings),
        "references": reference_delays(problems),
        "continued_at": continued_at,
        "points": points,
    }
    text = json.dumps(result, indent=1) + "\n"
    (folder / f"curve-{seed}.json").write_text(text, encoding="utf-8", newline="\n")
    saved.unlink(missing_ok=True)
    notes.unlink(missing_ok=True)
    return result
