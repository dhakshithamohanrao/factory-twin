"""A trained policy as plain arrays, so that planning needs neither PyTorch nor a GPU."""

from __future__ import annotations

from pathlib import Path

import numpy as np

from factory_twin.domain.models import FactoryState, Plan
from factory_twin.planners.cpsat import Weights, cost
from factory_twin.planners.problem import Problem, Sequences, build_problem, make_plan, schedule
from factory_twin.rl.dispatcher import (
    GLOBAL_FEATURES,
    ORDER_FEATURES,
    SLOTS,
    Array,
    Dispatcher,
)


class Policy:
    """Scores every waiting order with the same small network, and waiting as an empty order.

    Each row sees its order, the shop as a whole and the average of all rows, so the score of one
    order can depend on the others.
    """

    NAMES = ("w1", "b1", "w2", "b2", "w3", "b3")

    def __init__(self, arrays: dict[str, Array]) -> None:
        self.arrays = arrays

    @classmethod
    def load(cls, path: Path) -> Policy:
        with np.load(path) as data:
            return cls({name: data[name] for name in cls.NAMES})

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(path, **self.arrays)  # type: ignore[arg-type]

    def scores(self, observation: Array) -> Array:
        a = self.arrays
        rows = np.zeros((SLOTS + 1, ORDER_FEATURES + GLOBAL_FEATURES), dtype=np.float32)
        split = SLOTS * ORDER_FEATURES
        rows[:SLOTS, :ORDER_FEATURES] = observation[:split].reshape(SLOTS, ORDER_FEATURES)
        rows[:, ORDER_FEATURES:] = observation[split:]
        hidden = np.tanh(rows @ a["w1"].T + a["b1"])
        shared = np.broadcast_to(hidden.mean(axis=0), hidden.shape)
        hidden = np.tanh(np.concatenate([hidden, shared], axis=1) @ a["w2"].T + a["b2"])
        result: Array = (hidden @ a["w3"].T + a["b3"])[:, 0]
        return result


class RlPlanner:
    """Plays the policy forward from the current state.

    With `samples`, it also tries that many random variations and keeps the best plan.
    """

    def __init__(self, policy: Policy, samples: int = 0, name: str = "rl", seed: int = 0) -> None:
        self.policy, self.samples, self.name, self.seed = policy, samples, name, seed

    def plan(self, state: FactoryState) -> Plan:
        problem = build_problem(state)
        best = self._play(problem, None)
        if self.samples:
            rng = np.random.default_rng(self.seed)
            tries = [best, *(self._play(problem, rng) for _ in range(self.samples))]
            best = min(tries, key=lambda s: cost(problem, schedule(problem, s), Weights()))
        return make_plan(problem, best, self.name)

    def _play(self, problem: Problem, rng: np.random.Generator | None) -> Sequences:
        game = Dispatcher(problem)
        while not game.done:
            scores = np.where(game.mask(), self.policy.scores(game.observation()), -np.inf)
            if rng is not None:
                scores = scores + rng.gumbel(size=len(scores))
            game.step(int(np.argmax(scores)))
        return game.sequences
