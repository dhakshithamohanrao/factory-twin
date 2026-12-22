"""One decision each time a machine becomes free: which waiting step does it take next?

The same code is used for training and for planning. In training, the true end of a repair is
hidden from the observation. In planning, the expected end is used for both.
"""

from __future__ import annotations

from collections.abc import Mapping

import numpy as np
from numpy.typing import NDArray

from factory_twin.planners.problem import Problem, Sequences, Task

SLOTS = 12
"""Orders the policy can choose from, most urgent first. More orders wait for their turn."""
WAIT = SLOTS
ORDER_FEATURES = 9
GLOBAL_FEATURES = 9
OBSERVATION = SLOTS * ORDER_FEATURES + GLOBAL_FEATURES
SCALE = 120.0  # minutes; keeps most numbers between -3 and 3

Array = NDArray[np.float32]


class Dispatcher:
    def __init__(self, problem: Problem, true_free: Mapping[str, int] | None = None) -> None:
        """`true_free` says when broken machines really work again, if that differs."""
        self.problem = problem
        self.expected_free = dict(problem.machine_free)
        self.free = {**problem.machine_free, **(true_free or {})}
        self.ready = dict(problem.order_ready)
        self.waiting = problem.tasks_by_order()
        self.blocked = dict.fromkeys(self.free, 0)
        self.sequences: Sequences = {m: [] for m in self.free}
        self.finish = dict(problem.finished)
        self.now = problem.now
        self.machine = ""
        self.options: list[Task] = []
        self._shortest = {k: min(t.minutes.values()) for k, t in problem.tasks.items()}
        self._late = self.lateness()
        self._advance()

    @property
    def done(self) -> bool:
        return not self.waiting

    def lateness(self) -> float:
        """Priority times minutes late, if everything left went as fast as possible."""
        total = 0.0
        for order, info in self.problem.orders.items():
            end = self.finish.get(order)
            if end is None:
                end = max(self.ready[order], self.now) + self._work_left(order)
            total += info.priority * max(0.0, end - info.due)
        return total

    def _work_left(self, order: str) -> int:
        return sum(self._shortest[t.key] for t in self.waiting.get(order, ()))

    def _next_event(self, after: int) -> int | None:
        times = [*self.free.values(), *(self.ready[o] for o in self.waiting)]
        return min((t for t in times if t > after), default=None)

    def _advance(self) -> None:
        """Find the next machine that is free and has a step waiting."""
        if self.done:
            self.options = []
            return
        best: tuple[int, str] | None = None
        for machine in self.free:
            at = [self.ready[o] for o, tasks in self.waiting.items() if machine in tasks[0].minutes]
            if at:
                start = max(self.free[machine], self.blocked[machine], min(at))
                if best is None or start < best[0]:
                    best = (start, machine)
        assert best is not None
        self.now, self.machine = best
        options = [
            tasks[0]
            for order, tasks in self.waiting.items()
            if self.machine in tasks[0].minutes and self.ready[order] <= self.now
        ]
        options.sort(
            key=lambda t: (self.problem.orders[t.order].due - self._work_left(t.order), t.key)
        )
        self.options = options[:SLOTS]

    def mask(self) -> NDArray[np.bool_]:
        allowed = np.zeros(SLOTS + 1, dtype=np.bool_)
        allowed[: len(self.options)] = True
        allowed[WAIT] = self._next_event(self.now) is not None
        return allowed

    def step(self, action: int) -> float:
        """Carry out the choice. Returns the reward: minus the lateness it added."""
        if action == WAIT:
            event = self._next_event(self.now)
            if event is None:
                raise ValueError("there is nothing to wait for")
            self.blocked[self.machine] = event
        else:
            task = self.options[action]
            end = self.now + task.minutes[self.machine]
            self.sequences[self.machine].append(task.key)
            self.free[self.machine] = self.expected_free[self.machine] = end
            self.ready[task.order] = end
            self.waiting[task.order].pop(0)
            if not self.waiting[task.order]:
                del self.waiting[task.order]
                self.finish[task.order] = end
        self._advance()
        late = self.lateness()
        reward, self._late = self._late - late, late
        return reward / SCALE

    def _expected(self, machine: str) -> float:
        """Minutes until a machine is expected to be free. An overdue repair stays at 15."""
        if self.free[machine] <= self.now:
            return 0.0
        return max(15.0, self.expected_free[machine] - self.now)

    def observation(self) -> Array:
        rows = np.zeros((SLOTS, ORDER_FEATURES), dtype=np.float32)
        for i, task in enumerate(self.options):
            info, left = self.problem.orders[task.order], self._work_left(task.order)
            here = task.minutes[self.machine]
            others = [
                self._expected(m) + minutes
                for m, minutes in task.minutes.items()
                if m != self.machine
            ]
            rows[i] = (
                1.0,
                here / SCALE,
                (min(others) if others else 4 * SCALE) / SCALE,
                left / SCALE,
                np.clip((info.due - self.now - left) / SCALE, -4, 4),
                info.priority / 3,
                len(self.waiting[task.order]) / 4,
                (self.now - self.ready[task.order]) / SCALE,
                self._next_queue(task) / SCALE,
            )
        soon = [
            self.ready[o] - self.now
            for o, tasks in self.waiting.items()
            if self.machine in tasks[0].minutes and self.ready[o] > self.now
        ]
        waits = [self._expected(m) for m in self.free]
        # From expected times only: the true end of a repair must stay hidden.
        later = [w for w in waits if w > 0]
        later += [self.ready[o] - self.now for o in self.waiting if self.ready[o] > self.now]
        overall = np.array(
            (
                len(self.options) / SLOTS,
                len(self.waiting) / SLOTS,
                len(soon) / SLOTS,
                min(soon, default=4 * SCALE) / SCALE,
                min(later, default=4 * SCALE) / SCALE,
                max(waits) / SCALE,
                sum(w > 0 for w in waits) / len(waits),
                sum(self._work_left(o) for o in self.waiting) / (SCALE * len(self.free) * 4),
                sum(len(v) for v in self.waiting.values()) / (4 * SLOTS),
            ),
            dtype=np.float32,
        )
        result: Array = np.clip(np.concatenate([rows.ravel(), overall]), -10, 10)
        return result

    def _next_queue(self, task: Task) -> float:
        """Expected wait at the best machine for the step after this one."""
        tasks = self.waiting[task.order]
        if len(tasks) < 2:
            return 0.0
        return min(self._expected(m) for m in tasks[1].minutes)
