"""Keeps every event, proposal and decision. PostgreSQL in Docker, SQLite otherwise."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Column,
    DateTime,
    Float,
    Integer,
    MetaData,
    String,
    Table,
    create_engine,
    insert,
    select,
)
from sqlalchemy.pool import StaticPool

from factory_twin.domain.models import Event

metadata = MetaData()

events_table = Table(
    "events",
    metadata,
    Column("run", String(32), primary_key=True),
    Column("id", Integer, primary_key=True, autoincrement=False),
    Column("time", Float, nullable=False),
    Column("type", String(32), nullable=False),
    Column("event", JSON, nullable=False),
    Column("stored_at", DateTime(timezone=True), nullable=False),
)
records_table = Table(
    "records",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("run", String(32), nullable=False, index=True),
    Column("kind", String(32), nullable=False),  # proposal, approved, rejected, command
    Column("subject", String(32), nullable=False, index=True),
    Column("content", JSON, nullable=False),
    Column("stored_at", DateTime(timezone=True), nullable=False),
)


class Store:
    def __init__(self, url: str = "sqlite://") -> None:
        options: dict[str, Any] = {}
        if url == "sqlite://":  # in memory: all threads have to share one connection
            options = {"poolclass": StaticPool, "connect_args": {"check_same_thread": False}}
        self._engine = create_engine(url, **options)
        metadata.create_all(self._engine)

    def add_event(self, run: str, event: Event) -> None:
        row = {
            "run": run,
            "id": event.id,
            "time": event.time,
            "type": event.type.value,
            "event": event.model_dump(mode="json"),
            "stored_at": datetime.now(UTC),
        }
        known = select(events_table.c.id).where(
            events_table.c.run == run, events_table.c.id == event.id
        )
        with self._engine.begin() as db:
            # After a restart, the twin reads the shift again from its first event.
            if db.execute(known).first() is None:
                db.execute(insert(events_table).values(row))

    def events(self, run: str | None = None) -> list[Event]:
        query = select(events_table.c.event).order_by(events_table.c.stored_at, events_table.c.id)
        if run is not None:
            query = query.where(events_table.c.run == run)
        with self._engine.connect() as db:
            return [Event.model_validate(row.event) for row in db.execute(query)]

    def add_record(self, run: str, kind: str, subject: str, content: dict[str, Any]) -> None:
        with self._engine.begin() as db:
            db.execute(
                insert(records_table).values(
                    run=run,
                    kind=kind,
                    subject=subject,
                    content=content,
                    stored_at=datetime.now(UTC),
                )
            )

    def records(self, run: str) -> list[dict[str, Any]]:
        query = select(records_table).where(records_table.c.run == run).order_by(records_table.c.id)
        with self._engine.connect() as db:
            return [dict(row._mapping) for row in db.execute(query)]

    def close(self) -> None:
        self._engine.dispose()
