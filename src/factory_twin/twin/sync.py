"""Keeps the twin correct when messages arrive twice, late or not at all."""

from __future__ import annotations

from collections.abc import Callable

from factory_twin.domain.models import Event
from factory_twin.twin.state import StateTracker


class EventSync:
    """Applies events in the order of their number, each exactly once.

    Events that come too early wait until the gap before them is closed. `missing` says which
    events to ask the factory for again.
    """

    def __init__(self, on_applied: Callable[[Event], None] | None = None) -> None:
        self.tracker = StateTracker()
        self.next_id = 1
        self.duplicates = 0
        self._early: dict[int, Event] = {}
        self._highest_known = 0
        self._on_applied = on_applied

    def receive(self, event: Event) -> None:
        self.expect(event.id)
        if event.id < self.next_id or event.id in self._early:
            self.duplicates += 1
            return
        self._early[event.id] = event
        while (ready := self._early.pop(self.next_id, None)) is not None:
            self.tracker.apply(ready)
            self.next_id += 1
            if self._on_applied:
                self._on_applied(ready)

    def expect(self, last_id: int) -> None:
        """The factory says how many events it has sent, so a lost last message is noticed."""
        self._highest_known = max(self._highest_known, last_id)

    @property
    def missing(self) -> tuple[int, int] | None:
        """First and last number of the first gap, or None if the twin is up to date."""
        if self.next_id > self._highest_known:
            return None
        return self.next_id, min(self._early, default=self._highest_known + 1) - 1

    @property
    def in_sync(self) -> bool:
        return self.missing is None
