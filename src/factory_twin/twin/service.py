"""The live twin: follows the factory, proposes new plans and sends the approved one."""

from __future__ import annotations

import logging
import threading
import time
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

from factory_twin.bench.runner import WORST_FIRST
from factory_twin.bus import COMMANDS, EVENTS, HEARTBEAT, Bus, Message
from factory_twin.domain.models import (
    Event,
    EventType,
    FactoryState,
    MachineStatus,
    Plan,
    StepStatus,
)
from factory_twin.passports.repository import with_live_status
from factory_twin.planners.cpsat import CpSat, SolverSettings
from factory_twin.planners.problem import (
    build_problem,
    expected_up,
    make_plan,
    schedule,
    tardiness,
)
from factory_twin.planners.robust import RobustCpSat
from factory_twin.planners.rules import Dispatching, Planner, WaitForRepair
from factory_twin.planners.validator import validate
from factory_twin.twin.estimates import FailureHistory, RepairModel
from factory_twin.twin.store import Store
from factory_twin.twin.sync import EventSync
from factory_twin.twin.whatif import Forecast, simulate_plan

log = logging.getLogger(__name__)
Status = Literal["open", "approved", "rejected", "outdated"]


class NotPossible(RuntimeError):
    """The request does not fit the current situation. The text is shown to the planner."""


class Option(BaseModel):
    planner: str
    plan: Plan
    forecast: Forecast
    moved_steps: int


class Proposal(BaseModel):
    id: str
    run: str
    created_at: float
    reason: str
    options: list[Option]
    recommended: str
    seconds: float
    status: Status = "open"
    chosen: str | None = None
    request: str = ""
    """What the planner asked for in words, if anything."""
    understood: str = ""
    """How the request was read, written by code and not by the language model."""
    explanation: str = ""
    notes: list[str] = Field(default_factory=list)
    """Wishes that could not be used or met."""
    fallback: bool = False
    """True if the language model failed, so the request was not taken into account."""


SHIFT_START = 8 * 60


def clock(minutes: float) -> str:
    """Factory minutes as a time of day. The shift starts at 08:00."""
    total = round(SHIFT_START + minutes)
    return f"{total // 60 % 24:02d}:{total % 60:02d}"


def recommend(options: list[Option]) -> str:
    """The least average delay, where the usual case and the bad case count equally."""

    def score(option: Option) -> tuple[float, int]:
        forecast = option.forecast
        return forecast.average_delay + forecast.average_delay_bad, option.moved_steps

    return min(options, key=score).planner


def refresh(plan: Plan, state: FactoryState) -> Plan:
    """The same decisions with current times, without the steps that have started meanwhile."""
    problem = build_problem(state, freeze=0)
    left = {m: [k for k in keys if k in problem.tasks] for m, keys in plan.sequences().items()}
    if missing := set(problem.tasks) - {k for keys in left.values() for k in keys}:
        raise NotPossible(f"The factory has changed. The plan misses {sorted(missing)}.")
    sequences = {m: left.get(m, []) for m in state.machines}
    return make_plan(problem, sequences, plan.planner, **plan.info)


class TwinService:
    def __init__(
        self,
        bus: Bus,
        store: Store,
        *,
        settings: SolverSettings | None = None,
        runs: int = 100,
        passports: Path | None = None,
    ) -> None:
        self.bus = bus
        self.store = store
        self.runs = runs
        self.passports = passports
        self.history = FailureHistory(store.events())
        self.planners: list[Planner] = [
            WaitForRepair(),
            Dispatching("edd"),
            CpSat(settings=settings),
            CpSat(WORST_FIRST, settings, "cpsat-worst"),
            RobustCpSat(lambda machine: self.history.repair_model(machine), settings=settings),
        ]
        self.on_decision: Callable[[Proposal], None] | None = None
        self.proposals: list[Proposal] = []
        self.planning = False
        self.version = 0
        """Goes up with every change, so that screens know when to update."""
        self._lock = threading.RLock()
        self._run = ""
        self._sync = EventSync()
        self._factory_now = 0.0
        self._gap_since: float | None = None
        self._started = False
        self._slow = False
        self._reasons: list[str] = []
        self._overdue_told: dict[str, float] = {}
        self._wake = threading.Event()
        self._stop = threading.Event()
        bus.subscribe(EVENTS, self._on_event_message)
        bus.subscribe(HEARTBEAT, self._on_heartbeat)

    # From the factory

    def _follow(self, run: str) -> None:
        if run == self._run:
            return
        self._run = run
        self._sync = EventSync(on_applied=self._applied)
        self._factory_now, self._gap_since, self._started = 0.0, None, False
        self._reasons, self._overdue_told, self._slow = [], {}, False
        self.proposals = []

    def _on_event_message(self, message: Message) -> None:
        with self._lock:
            self._follow(message["run"])
            self._sync.receive(Event.model_validate(message["event"]))
            self._changed()

    def _on_heartbeat(self, message: Message) -> None:
        with self._lock:
            self._follow(message["run"])
            self._sync.expect(int(message["last_id"]))
            self._factory_now = max(self._factory_now, float(message["now"]))
            self._ask_for_missing()
            self._check_overdue()
            self._changed()

    def _ask_for_missing(self) -> None:
        gap = self._sync.missing
        if gap is None:
            self._gap_since = None
            return
        now = time.monotonic()
        # Late messages often arrive by themselves, so wait a moment before asking.
        if self._gap_since is None or now - self._gap_since > 2:
            self._gap_since = now
            self._command("resend", first=gap[0], last=gap[1])

    def _applied(self, event: Event) -> None:
        self.store.add_event(self._run, event)
        self.history.apply(event)
        match event.type:
            case EventType.PLAN_APPLIED:
                self._started = True
            case EventType.MACHINE_DOWN:
                self._need_plan(f"{event.machine} failed")
            case EventType.MACHINE_UP:
                self._overdue_told.pop(str(event.machine), None)
                self._need_plan(f"{event.machine} works again")
            case EventType.ORDER_CREATED if self._started:
                self._need_plan(f"rush order {event.order}")
            case _:
                pass

    def _check_overdue(self) -> None:
        for machine_id, machine in self._sync.tracker.state.machines.items():
            if machine.down_since is None or machine.repair_estimate is None:
                continue
            limit = self._overdue_told.get(
                machine_id, machine.down_since + machine.repair_estimate + 1
            )
            if self._factory_now >= limit:
                self._overdue_told[machine_id] = expected_up(machine, self._factory_now) + 1
                self._need_plan(f"the repair of {machine_id} takes longer than announced")

    def _need_plan(self, reason: str) -> None:
        for proposal in self.proposals:
            if proposal.status == "open":
                self._decide(proposal, "outdated")
        self._reasons.append(reason)
        self._wake.set()

    # Planning

    def run(self) -> None:
        """Make proposals until `stop` is called."""
        while not self._stop.is_set():
            self._wake.wait(0.5)
            self._wake.clear()
            try:
                self.make_proposal()
            except Exception:
                log.exception("planning failed")

    def stop(self) -> None:
        self._stop.set()
        self._wake.set()

    def make_proposal(self) -> Proposal | None:
        """Work on the latest trigger, if there is one."""
        with self._lock:
            if not self._reasons or not self._sync.in_sync:
                return None
            reason, self._reasons = " and ".join(dict.fromkeys(self._reasons)), []
            run, state = self._run, self.snapshot()
            if not state.pending():
                self._changed()
                return None
            models = {m: self.history.repair_model(m) for m in state.machines}
            self.planning = True
            self._changed()
        begin = time.perf_counter()
        try:
            options = []
            old = state.plan.machine_of() if state.plan else {}
            for planner in self.planners:
                plan = planner.plan(state)
                if problems := validate(plan, state):
                    log.error("%s made an impossible plan: %s", planner.name, problems)
                    continue
                options.append(
                    Option(
                        planner=planner.name,
                        plan=plan,
                        forecast=simulate_plan(state, plan, repairs=models, runs=self.runs),
                        moved_steps=sum(old.get(k, m) != m for k, m in plan.machine_of().items()),
                    )
                )
        finally:
            with self._lock:
                self.planning = False
                self._changed()
        proposal = Proposal(
            id=uuid.uuid4().hex[:8],
            run=run,
            created_at=state.now,
            reason=reason,
            options=options,
            recommended=recommend(options),
            seconds=round(time.perf_counter() - begin, 2),
        )
        with self._lock:
            if run != self._run:
                return None
            if self._reasons:  # something else happened while planning
                proposal.status = "outdated"
            self.proposals.append(proposal)
            self.store.add_record(run, "proposal", proposal.id, proposal.model_dump(mode="json"))
            self._changed()
        return proposal

    def snapshot_for_request(self) -> tuple[str, FactoryState, dict[str, RepairModel]]:
        """Shows that planning has started, and returns what the agent works on."""
        with self._lock:
            state = self.snapshot()
            if self.planning or self._reasons:
                raise NotPossible("Another plan is being made. Please wait a moment.")
            if not self._sync.in_sync or not state.pending():
                raise NotPossible("There is nothing to plan right now.")
            self.planning = True
            self._changed()
            return self._run, state, {m: self.history.repair_model(m) for m in state.machines}

    def add_proposal(self, proposal: Proposal | None) -> None:
        """Show the agent's proposal, or end planning without one."""
        with self._lock:
            self.planning = False
            if proposal is not None and proposal.run == self._run:
                if self._reasons:
                    proposal.status = "outdated"
                else:
                    for old in self.proposals:
                        if old.status == "open":
                            self._decide(old, "outdated")
                self.proposals.append(proposal)
                content = proposal.model_dump(mode="json")
                self.store.add_record(self._run, "proposal", proposal.id, content)
            self._changed()

    # From the planner

    def approve(self, proposal_id: str, planner: str | None = None) -> Plan:
        """The only way in which a plan reaches the factory."""
        with self._lock:
            proposal = self._open(proposal_id)
            planner = planner or proposal.recommended
            option = next((o for o in proposal.options if o.planner == planner), None)
            if option is None:
                raise NotPossible(f"There is no plan by {planner} in this proposal.")
            state = self.snapshot()
            plan = refresh(option.plan, state)
            if problems := validate(plan, state):
                raise NotPossible("The plan does not fit any more: " + ", ".join(problems))
            plan = plan.model_copy(
                update={"version": (state.plan.version if state.plan else 0) + 1}
            )
            proposal.chosen = planner
            self._decide(proposal, "approved")
            self._command("plan", plan=plan.model_dump(mode="json"), proposal=proposal.id)
            return plan

    def reject(self, proposal_id: str) -> None:
        with self._lock:
            self._decide(self._open(proposal_id), "rejected")

    def break_machine(self, machine: str, estimate: float) -> None:
        with self._lock:
            known = self._sync.tracker.state.machines
            if machine not in known:
                raise NotPossible(f"There is no machine {machine}.")
            if known[machine].status is MachineStatus.DOWN:
                raise NotPossible(f"{machine} is down already.")
            self._command("break", machine=machine, estimate=estimate)

    def new_shift(self, seed: int | None = None) -> None:
        with self._lock:
            self._command("reset", **({} if seed is None else {"seed": seed}))

    def _open(self, proposal_id: str) -> Proposal:
        proposal = next((p for p in self.proposals if p.id == proposal_id), None)
        if proposal is None:
            raise NotPossible("This proposal does not exist in the current shift.")
        if proposal.status != "open":
            raise NotPossible(f"This proposal is {proposal.status} already.")
        return proposal

    def _decide(self, proposal: Proposal, status: Status) -> None:
        proposal.status = status
        if self.on_decision:
            self.on_decision(proposal)
        self.store.add_record(self._run, status, proposal.id, {"chosen": proposal.chosen})
        self._changed()

    def _command(self, kind: str, **content: Any) -> None:
        if kind not in ("resend", "pace"):
            subject = str(content.get("machine") or content.get("proposal") or "shift")
            self.store.add_record(self._run, "command", subject, {"type": kind, **content})
        self.bus.publish(COMMANDS, {"type": kind, "run": self._run, **content})

    # For the screen

    def passport(self, machine: str) -> dict[str, Any]:
        """The Asset Administration Shell of a machine with its current status."""
        path = self.passports / f"{machine}.json" if self.passports else None
        with self._lock:
            state = self.snapshot().machines.get(machine)
        if state is None or path is None or not path.exists():
            raise NotPossible(f"There is no passport for {machine}.")
        up = expected_up(state, self._factory_now) if state.down_since is not None else None
        values = {"status": state.status.value, "down_since": state.down_since, "expected_up": up}
        return with_live_status(path, values)

    def _changed(self) -> None:
        self.version += 1
        waiting = bool(self._reasons) or self.planning
        waiting = waiting or any(p.status == "open" for p in self.proposals)
        if waiting != self._slow:
            self._slow = waiting
            self._command("pace", slow=waiting)

    def snapshot(self) -> FactoryState:
        with self._lock:
            return self._sync.tracker.snapshot(self._factory_now)

    def view(self) -> dict[str, Any]:
        """What the dashboard shows. Finished work, running work and the current forecast."""
        with self._lock:
            state = self.snapshot()
            events_missing = not self._sync.in_sync
            proposal = next((p for p in reversed(self.proposals) if p.status != "outdated"), None)
            proposal = proposal.model_copy(deep=True) if proposal else None
            planning, run, version = self.planning, self._run, self.version
            log_tail = self.store.records(run)[-8:] if run else []
        problem = build_problem(state, freeze=0)
        slots = {}
        if all(k in problem.old_machine for k in problem.tasks):
            slots = schedule(problem, problem.old_sequences)
        late = tardiness(problem, slots) if slots or not problem.tasks else {}
        bars = [
            {
                "order": s.operation.order_id,
                "step": s.operation.step,
                "machine": s.machine,
                "start": s.started,
                "end": s.finished
                if s.status is StepStatus.DONE
                else problem.machine_free[str(s.machine)],
                "status": s.status.value,
            }
            for s in state.steps.values()
            if s.status is not StepStatus.PENDING
        ]
        bars += [
            {
                "order": problem.tasks[k].order,
                "step": problem.tasks[k].step,
                "machine": slot.machine,
                "start": slot.start,
                "end": slot.end,
                "status": "pending",
            }
            for k, slot in slots.items()
        ]
        return {
            "version": version,
            "run": run,
            "now": state.now,
            "in_sync": not events_missing,
            "planning": planning,
            "plan": {"planner": state.plan.planner, "version": state.plan.version}
            if state.plan
            else None,
            "machines": [
                {
                    "id": m,
                    "status": s.status.value,
                    "step": s.step,
                    "capabilities": s.machine.capabilities,
                    "down_since": s.down_since,
                    "expected_up": expected_up(s, state.now) if s.down_since is not None else None,
                }
                for m, s in state.machines.items()
            ],
            "orders": [
                {
                    "id": o.id,
                    "due": o.due,
                    "priority": o.priority,
                    "customer": o.customer,
                    "late": late.get(o.id, 0.0),
                    "done": all(
                        state.steps[op.key].status is StepStatus.DONE for op in o.operations
                    ),
                }
                for o in state.orders.values()
            ],
            "bars": bars,
            "proposal": None
            if proposal is None
            else {
                **proposal.model_dump(mode="json", exclude={"options"}),
                "options": [
                    o.model_dump(mode="json", exclude={"plan": {"info"}}) for o in proposal.options
                ],
            },
            "log": [
                {"kind": r["kind"], "subject": r["subject"], "content": r["content"].get("type")}
                for r in log_tail
            ],
        }
