"""The six tools of the agent. None of them can change the factory."""

from __future__ import annotations

import uuid
from collections.abc import Callable, Mapping
from typing import Any

from factory_twin.agent.wishes import Checked, Goal, Restriction, broken_wishes
from factory_twin.bench.runner import WORST_FIRST
from factory_twin.domain.models import FactoryState, MachineStatus, Plan
from factory_twin.planners.cpsat import CpSat, SolverSettings
from factory_twin.planners.problem import build_problem, expected_up
from factory_twin.planners.robust import RobustCpSat
from factory_twin.planners.rules import Dispatching, Planner, WaitForRepair
from factory_twin.planners.validator import validate
from factory_twin.twin.estimates import RepairModel
from factory_twin.twin.service import Option, Proposal, clock
from factory_twin.twin.whatif import Forecast, simulate_plan

Propose = Callable[[Proposal], None]
PLANNER_OF: dict[Goal, str] = {
    "least_total_delay": "cpsat",
    "protect_worst_order": "cpsat-worst",
    "robust_to_repair_time": "robust",
}


class Toolbox:
    """Works on one snapshot of the factory, so all plans answer the same question."""

    def __init__(
        self,
        state: FactoryState,
        repairs: Mapping[str, RepairModel] | None = None,
        *,
        settings: SolverSettings | None = None,
        runs: int = 100,
        propose: Propose | None = None,
        run_id: str = "",
    ) -> None:
        self.state = state
        self.repairs = dict(repairs or {})
        self.settings = settings
        self.runs = runs
        self.wishes = Checked()
        self.plans: dict[str, Plan] = {}
        self.forecasts: dict[str, Forecast] = {}
        self.conflicts: list[str] = []
        self._propose = propose
        self._run_id = run_id

    def get_state(self) -> dict[str, Any]:
        machines = {}
        for m, s in self.state.machines.items():
            waiting = self.state.plan.sequences().get(m, []) if self.state.plan else []
            machines[m] = {
                "status": s.status.value,
                "skills": sorted(s.machine.capabilities),
                "planned_steps": sum(self.state.steps[k].started is None for k in waiting),
            }
        open_orders = {op.order_id for op in self.state.pending()}
        orders = {
            o.id: {
                "customer": o.customer,
                "due": clock(o.due),
                "priority": o.priority,
                **({"note": o.note} if o.note else {}),
            }
            for o in self.state.orders.values()
            if o.id in open_orders
        }
        return {"now": clock(self.state.now), "machines": machines, "open_orders": orders}

    def estimate_repair(self) -> dict[str, dict[str, Any]]:
        """For each broken machine, when it should work again and how late that can get."""
        result = {}
        for m, s in self.state.machines.items():
            if s.status is not MachineStatus.DOWN or s.down_since is None:
                continue
            model = self.repairs.get(m, RepairModel())
            passed, announced = self.state.now - s.down_since, s.repair_estimate or 60.0
            result[m] = {
                "announced_end": clock(expected_up(s, self.state.now)),
                "end_in_nine_of_ten_cases_before": clock(
                    s.down_since + model.quantile(announced, 0.9, passed)
                ),
                "past_repairs": model.repairs,
            }
        return result

    def make_plan(self, planner: str) -> dict[str, Any]:
        restrict = Restriction(self.wishes)
        makers: dict[str, Callable[[], Planner]] = {
            "wait": WaitForRepair,
            "edd": lambda: Dispatching("edd", restrict),
            "cpsat": lambda: CpSat(settings=self.settings, restrict=restrict),
            "cpsat-worst": lambda: CpSat(WORST_FIRST, self.settings, "cpsat-worst", restrict),
            "robust": lambda: RobustCpSat(
                lambda m: self.repairs.get(m, RepairModel()),
                settings=self.settings,
                restrict=restrict,
            ),
        }
        plan = makers[planner]().plan(self.state)
        problems = validate(plan, self.state)
        if planner != "wait" and not restrict.conflicts:
            frozen = set(build_problem(self.state).frozen)
            problems += broken_wishes(plan, self.state, self.wishes, frozen)
        if problems:
            return {"plan": planner, "rejected": problems}
        self.plans[planner] = plan
        self.conflicts = list(dict.fromkeys([*self.conflicts, *restrict.conflicts]))
        return {"plan": planner, "conflicts": restrict.conflicts}

    def simulate_plan(self, planner: str) -> Forecast:
        forecast = simulate_plan(
            self.state, self.plans[planner], repairs=self.repairs, runs=self.runs
        )
        self.forecasts[planner] = forecast
        return forecast

    def compare_plans(self) -> dict[str, Any]:
        """Rounded results of all simulated plans, and which one fits the wishes best."""
        plans: dict[str, dict[str, Any]] = {}
        for name, f in self.forecasts.items():
            plans[name] = {
                "average_delay_min": round(f.average_delay),
                "average_delay_in_bad_cases_min": round(f.average_delay_bad),
                "worst_order_delay_min": round(f.worst_order),
                "late_orders": round(f.late_orders),
                "moved_steps": self._moved(name),
            }
            if self.wishes.on_time:
                plans[name]["chance_on_time_percent"] = {
                    o: round(100 * (1 - f.late_share[o])) for o in self.wishes.on_time
                }
        return {"recommended": self.best(), "plans": plans}

    def best(self) -> str:
        """First the orders that must be on time, then the usual and the bad case together."""

        def score(name: str) -> tuple[float, float, int]:
            f = self.forecasts[name]
            missed = sum(f.late_share[o] for o in self.wishes.on_time)
            return round(missed, 1), f.average_delay + f.average_delay_bad, self._moved(name)

        choices = [n for n in self.forecasts if n != "wait"] or list(self.forecasts)
        return min(choices, key=score)

    def propose_plan(self, reason: str, seconds: float, **texts: Any) -> Proposal:
        """Show the plans to the person. Only that person can send one to the factory."""
        proposal = Proposal(
            id=uuid.uuid4().hex[:8],
            run=self._run_id,
            created_at=self.state.now,
            reason=reason,
            options=[
                Option(
                    planner=n,
                    plan=self.plans[n],
                    forecast=self.forecasts[n],
                    moved_steps=self._moved(n),
                )
                for n in self.forecasts
            ],
            recommended=self.best(),
            seconds=round(seconds, 2),
            **texts,
        )
        if self._propose:
            self._propose(proposal)
        return proposal

    def _moved(self, name: str) -> int:
        old = self.state.plan.machine_of() if self.state.plan else {}
        return sum(old.get(k, m) != m for k, m in self.plans[name].machine_of().items())
