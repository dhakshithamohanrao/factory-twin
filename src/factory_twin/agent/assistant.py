"""Connects the agent to the live twin."""

from __future__ import annotations

import logging
import threading
import uuid
from pathlib import Path

from factory_twin.agent.graph import TIME_LIMIT, Agent, Trace
from factory_twin.agent.model import ChatModel
from factory_twin.agent.tools import Toolbox
from factory_twin.planners.cpsat import SolverSettings
from factory_twin.twin.service import Proposal, TwinService

log = logging.getLogger(__name__)


class Assistant:
    def __init__(
        self,
        twin: TwinService,
        model: ChatModel | None,
        *,
        settings: SolverSettings | None = None,
        time_limit: float = TIME_LIMIT,
        traces: Path | None = None,
    ) -> None:
        self.twin, self.model, self.settings = twin, model, settings
        self.time_limit, self.traces = time_limit, traces
        self._waiting: dict[str, Agent] = {}
        twin.on_decision = self._decided

    def ask(self, request: str) -> threading.Thread:
        """Start working on a request. The result appears as a proposal."""
        run, state, repairs = self.twin.snapshot_for_request()

        def work() -> None:
            proposal: Proposal | None = None
            try:
                tools = Toolbox(
                    state, repairs, settings=self.settings, runs=self.twin.runs, run_id=run
                )
                path = self.traces / f"{uuid.uuid4().hex[:8]}.jsonl" if self.traces else None
                agent = Agent(tools, self.model, time_limit=self.time_limit, trace=Trace(path))
                proposal = agent.start(request, "your request")
                self._waiting[proposal.id] = agent
            except Exception:
                log.exception("the agent failed")
            finally:
                self.twin.add_proposal(proposal)

        thread = threading.Thread(target=work, name="agent", daemon=True)
        thread.start()
        return thread

    def _decided(self, proposal: Proposal) -> None:
        agent = self._waiting.pop(proposal.id, None)
        if agent is not None and proposal.status != "open":
            agent.finish(proposal.status)
