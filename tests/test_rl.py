"""The learning environment follows the same rules as the planners."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from factory_twin.bench.scenario import load_scenario
from factory_twin.domain import FactoryState, MachineStatus
from factory_twin.planners.problem import build_problem, schedule, tardiness
from factory_twin.planners.validator import validate
from factory_twin.rl.dispatcher import (
    GLOBAL_FEATURES,
    OBSERVATION,
    ORDER_FEATURES,
    WAIT,
    Dispatcher,
)
from factory_twin.rl.policy import Policy, RlPlanner

gym = pytest.importorskip("gymnasium")
CONFIGS = Path(__file__).parents[1] / "configs"


@pytest.fixture(scope="module")
def broken() -> FactoryState:
    from factory_twin.rl.env import make_situation

    return make_situation(load_scenario("S1", CONFIGS)[1], 100_001, "failure")


def random_policy(seed: int = 0) -> Policy:
    rng = np.random.default_rng(seed)
    shapes = {"w1": (16, ORDER_FEATURES + GLOBAL_FEATURES), "w2": (16, 32), "w3": (1, 16)}
    arrays = {name: rng.normal(size=shape).astype(np.float32) for name, shape in shapes.items()}
    arrays |= {f"b{i}": np.zeros(n, dtype=np.float32) for i, n in ((1, 16), (2, 16), (3, 1))}
    return Policy(arrays)


def test_gymnasium_accepts_the_environment(broken: FactoryState) -> None:
    from gymnasium.utils.env_checker import check_env

    from factory_twin.rl.env import SchedulingEnv

    env = SchedulingEnv([broken])
    # The checker tries random actions, so masked actions must be allowed ones there.
    env.reset(seed=0)
    env.action_space.seed(0)
    check_env(FirstAllowed(env), skip_render_check=True)


class FirstAllowed(gym.ActionWrapper):  # type: ignore[misc]
    def action(self, action: np.int64) -> np.int64:
        allowed = np.flatnonzero(self.env.unwrapped.action_masks())
        return action if action in allowed else allowed[0]


@pytest.mark.parametrize("seed", range(5))
def test_rewards_add_up_to_the_lateness_of_a_valid_plan(broken: FactoryState, seed: int) -> None:
    problem = build_problem(broken)
    rng = np.random.default_rng(seed)
    game = Dispatcher(problem)
    before, total = game.lateness(), 0.0
    while not game.done:
        total += game.step(int(rng.choice(np.flatnonzero(game.mask()))))
    assert total == pytest.approx((before - game.lateness()) / 120)
    assert sorted(k for keys in game.sequences.values() for k in keys) == sorted(problem.tasks)
    # Waiting costs time in the game, while the plan starts each step as early as it can.
    late = tardiness(problem, schedule(problem, game.sequences))
    planned = sum(problem.orders[o].priority * t for o, t in late.items())
    assert planned <= game.lateness() + 1e-6


def test_the_true_repair_time_stays_hidden(broken: FactoryState) -> None:
    problem = build_problem(broken)
    down = next(m for m, s in broken.machines.items() if s.status is MachineStatus.DOWN)
    end = problem.machine_free[down]
    games = [Dispatcher(problem, {down: end + extra}) for extra in (0, 45, 200)]
    steps = 0
    while games[0].now < end and all(g.now == games[0].now for g in games) and not games[0].done:
        views = [g.observation() for g in games]
        assert all((v == views[0]).all() for v in views)
        steps += 1
        action = 0 if games[0].options else WAIT
        for g in games:
            g.step(action)
    assert steps > 3


@pytest.mark.parametrize("samples", [0, 5])
def test_policy_plans_are_valid(broken: FactoryState, samples: int, tmp_path: Path) -> None:
    random_policy().save(tmp_path / "p.npz")
    planner = RlPlanner(Policy.load(tmp_path / "p.npz"), samples)
    plan = planner.plan(broken)
    assert validate(plan, broken) == []
    assert planner.plan(broken).assignments == plan.assignments


def test_numpy_and_pytorch_give_the_same_scores() -> None:
    torch = pytest.importorskip("torch")
    pytest.importorskip("sb3_contrib")
    from factory_twin.rl.network import Scorer

    scorer = Scorer(width=16, value_width=8)
    x = np.random.default_rng(0).normal(size=(4, OBSERVATION)).astype(np.float32)
    with torch.no_grad():
        expected = scorer.forward_actor(torch.from_numpy(x)).numpy()
    policy = scorer.export()
    assert np.allclose([policy.scores(row) for row in x], expected, atol=1e-5)
