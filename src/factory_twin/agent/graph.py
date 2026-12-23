"""The agent's workflow: assess, generate, simulate, compare, explain, propose, wait.

The language model only reads the request. Code writes the explanation, because in tests a small
model often made false statements with correct numbers. With `model_explains`, the model writes it.
If the model fails or runs out of time, the plain optimizer plan is proposed instead.
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from pathlib import Path
from typing import Any, Literal, TypedDict

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt
from pydantic import ValidationError

from factory_twin.agent import texts
from factory_twin.agent.model import ChatModel, ModelError
from factory_twin.agent.numbers import unsupported
from factory_twin.agent.tools import PLANNER_OF, Toolbox
from factory_twin.agent.wishes import Goal, Wishes, check, form
from factory_twin.twin.service import Proposal

TIME_LIMIT = 30.0
"""Seconds that the language model may use in total."""
DEFAULT_GOALS: tuple[Goal, ...] = ("least_total_delay", "robust_to_repair_time")


class Run(TypedDict, total=False):
    request: str
    reason: str
    language: texts.Language
    situation: dict[str, Any]
    planners: list[str]
    facts: dict[str, Any]
    explanation: str
    notes: list[str]
    fallback: bool
    proposal: str
    decision: str


class Trace:
    """One line per step: what went in, what came out and how long it took."""

    def __init__(self, path: Path | None = None) -> None:
        self.steps: list[dict[str, Any]] = []
        self._path = path

    def call(self, name: str, work: Callable[[], Any], **inputs: Any) -> Any:
        begin = time.perf_counter()
        row: dict[str, Any] = {"step": name, "input": inputs}
        try:
            result = work()
            row["output"] = result.model_dump() if hasattr(result, "model_dump") else result
            return result
        except Exception as error:
            row["error"] = f"{type(error).__name__}: {error}"
            raise
        finally:
            row["seconds"] = round(time.perf_counter() - begin, 3)
            self.steps.append(row)
            if self._path:
                self._path.parent.mkdir(parents=True, exist_ok=True)
                with self._path.open("a", encoding="utf-8") as file:
                    file.write(json.dumps(row, ensure_ascii=False, default=str) + "\n")


class Agent:
    """Handles one request on one snapshot of the factory."""

    def __init__(
        self,
        tools: Toolbox,
        model: ChatModel | None,
        *,
        time_limit: float = TIME_LIMIT,
        model_explains: bool = False,
        trace: Trace | None = None,
    ) -> None:
        self.tools, self.model, self.model_explains = tools, model, model_explains
        self.trace = trace or Trace()
        self.proposal: Proposal | None = None
        self._left = time_limit
        self._begin = time.perf_counter()
        graph = StateGraph(Run)
        graph.add_node("assess", self._assess)
        graph.add_node("generate", self._generate)
        graph.add_node("simulate", self._simulate)
        graph.add_node("compare", self._compare)
        graph.add_node("explain", self._explain)
        graph.add_node("propose", self._propose)
        graph.add_node("wait", self._wait)
        graph.add_edge(START, "assess")
        graph.add_edge("assess", "generate")
        graph.add_edge("generate", "simulate")
        graph.add_edge("simulate", "compare")
        graph.add_edge("compare", "explain")
        graph.add_edge("explain", "propose")
        graph.add_edge("propose", "wait")
        graph.add_edge("wait", END)
        self._graph = graph.compile(checkpointer=InMemorySaver())
        self._config: Any = {"configurable": {"thread_id": "1"}}

    def start(self, request: str, reason: str = "request") -> Proposal:
        """Run until the proposal is made. Then the workflow pauses for the person."""
        self._graph.invoke({"request": request, "reason": reason}, self._config)
        assert self.proposal is not None
        return self.proposal

    def finish(self, decision: Literal["approved", "rejected", "outdated"]) -> None:
        self._graph.invoke(Command(resume=decision), self._config)

    def _chat(self, step: str, system: str, user: str, schema: dict[str, Any] | None = None) -> str:
        if self.model is None:
            raise ModelError("no language model is set up")
        model, begin = self.model, time.perf_counter()
        try:
            answer: str = self.trace.call(
                step,
                lambda: model.chat(system, user, seconds=self._left, schema=schema),
                model=model.name,
                user=user,
            )
            return answer
        finally:
            self._left -= time.perf_counter() - begin

    def _assess(self, state: Run) -> Run:
        request = state["request"].strip()
        situation = self.trace.call("get_state", self.tools.get_state)
        repair = self.trace.call("estimate_repair", self.tools.estimate_repair)
        result: Run = {
            "language": texts.language_of(request),
            "situation": {**situation, "repairs": repair},
            "notes": [],
            "fallback": False,
        }
        if not request:
            return {**result, "planners": [PLANNER_OF[g] for g in DEFAULT_GOALS]}
        try:
            answer = self._chat(
                "read_request",
                texts.READ_REQUEST,
                texts.read_request(request, situation),
                form(),
            )
            wishes = check(Wishes.model_validate_json(answer), request, self.tools.state)
        except (ModelError, ValidationError):
            return {**result, "planners": ["cpsat"], "fallback": True}
        self.tools.wishes = wishes
        goals = wishes.goals or list(DEFAULT_GOALS)
        # The plain optimizer always takes part, so the choice can never be worse by its measure.
        planners = list(dict.fromkeys(["cpsat", *(PLANNER_OF[g] for g in goals)]))
        return {**result, "planners": planners, "notes": wishes.ignored}

    def _generate(self, state: Run) -> Run:
        names = ["wait", *state["planners"]]
        with ThreadPoolExecutor(2) as pool:
            jobs = {n: pool.submit(self._make, n) for n in names}
            results = {n: job.result() for n, job in jobs.items()}
        made = [n for n in names if n in self.tools.plans]
        lost = [f"{n}: {', '.join(results[n]['rejected'])}" for n in names if n not in made]
        return {"planners": made, "notes": [*state["notes"], *self.tools.conflicts, *lost]}

    def _make(self, name: str) -> dict[str, Any]:
        result: dict[str, Any] = self.trace.call(
            "make_plan",
            lambda: self.tools.make_plan(name),
            planner=name,
            wishes=self.tools.wishes.model_dump(),
        )
        return result

    def _simulate(self, state: Run) -> Run:
        for name in state["planners"]:
            self.trace.call("simulate_plan", partial(self.tools.simulate_plan, name), plan=name)
        return {}

    def _compare(self, state: Run) -> Run:
        result = self.trace.call("compare_plans", self.tools.compare_plans)
        names = texts.NAMES[state["language"]]
        facts = {
            "recommended": names[result["recommended"]],
            "plans": {names[n]: values for n, values in result["plans"].items()},
            "simulated_futures_per_plan": self.tools.runs,
            "repairs": state["situation"]["repairs"],
            "wishes": self.tools.wishes.model_dump(exclude={"goals", "ignored"}),
            "wishes_not_met": state["notes"],
        }
        return {"facts": facts}

    def _explain(self, state: Run) -> Run:
        facts, language = state["facts"], state["language"]
        plain = texts.plain_explanation(facts, language)
        if not self.model_explains or state["fallback"] or not state["request"].strip():
            return {"explanation": plain}
        system = texts.EXPLAIN.format(language="German" if language == "de" else "English")
        user = f"Results:\n{json.dumps(facts, ensure_ascii=False, indent=1)}"
        for _ in range(2):
            try:
                text = self._chat("explain", system, user).strip()
            except ModelError:
                break
            wrong = unsupported(text, facts)
            self.trace.call("check_numbers", partial(list, wrong))
            if text and not wrong:
                return {"explanation": text}
            user += f"\n\nYour last text used {', '.join(wrong)}, which the results do not contain."
        return {"explanation": plain}

    def _propose(self, state: Run) -> Run:
        self.proposal = self.trace.call(
            "propose_plan",
            lambda: self.tools.propose_plan(
                state["reason"],
                time.perf_counter() - self._begin,
                request=state["request"],
                understood=""
                if state["fallback"] or not state["request"].strip()
                else texts.understood(self.tools.wishes, state["language"]),
                explanation=state["explanation"],
                notes=state["notes"],
                fallback=state["fallback"],
            ),
        )
        assert self.proposal is not None
        return {"proposal": self.proposal.id}

    def _wait(self, state: Run) -> Run:
        decision = interrupt({"proposal": state["proposal"]})
        self.trace.call("decision", lambda: decision, proposal=state["proposal"])
        return {"decision": decision}
