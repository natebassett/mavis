"""A permanent record of every action: what was asked, by whom, what was decided and why."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, datetime
from itertools import pairwise
from typing import Any

from mavis.actions.contracts import Action, Stage
from mavis.capabilities import Requester, Source
from mavis.database import Database

# Exact phrases need no explanation, and older records do not say.
_HOW_IT_WAS_CHOSEN = {
    Source.MODEL: "The language model worked that out from what was said.",
    Source.ROUTINE: "That was a routine I was taught.",
}


@dataclass(frozen=True, slots=True)
class AuditEvent:
    """One stage an action reached, and who caused it."""

    request_id: str
    at: datetime
    stage: Stage
    summary: str
    message: str
    by: Requester
    steps: tuple[dict[str, Any], ...]
    source: Source


class AuditTrail:
    """Adds and reads events. It has no way to change or delete one."""

    def __init__(self, database: Database) -> None:
        self._database = database

    def record(self, action: Action, by: Requester) -> None:
        """Save the stage an action has reached."""
        message = action.message
        if not action.steps and action.result is not None and action.stage is Stage.REFUSED:
            # The full message can repeat text that a model made up, or copied from the user.
            message = f"That was not possible ({action.result.error_code.replace('_', ' ')})."
        steps = [
            {
                "action": step.action,
                "target": step.target,
                "parameters": dict(step.parameters),
                "changes": dict(step.changes),
                "risk": step.risk.name.lower(),
            }
            for step in action.steps
        ]
        with self._database.connect() as connection:
            connection.execute(
                "INSERT INTO action_events (request_id, at, stage, summary, message, steps, "
                "member_id, method, confidence, source) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    action.request.request_id,
                    action.at.isoformat(),
                    action.stage,
                    action.summary,
                    message,
                    # Anything unusual a future capability uses is saved as text, not refused.
                    json.dumps(steps, default=str),
                    by.member_id,
                    by.method,
                    by.confidence,
                    action.request.source,
                ),
            )

    def events_for(self, request_id: str) -> tuple[AuditEvent, ...]:
        """Return everything that happened to one request, oldest first."""
        return self._select("WHERE request_id = ? ORDER BY id", request_id)

    def recent(self, limit: int = 10) -> tuple[AuditEvent, ...]:
        """Return the latest event of each recent request, newest first."""
        return self._select(
            "WHERE id IN (SELECT MAX(id) FROM action_events GROUP BY request_id) "
            "ORDER BY id DESC LIMIT ?",
            limit,
        )

    def done_by(self, member_id: str, source: Source, after: datetime) -> tuple[AuditEvent, ...]:
        """Return what one person asked for that then succeeded, oldest first."""
        events = self._select(
            "WHERE stage = ? AND member_id = ? AND source = ? AND at > ? ORDER BY id",
            Stage.SUCCEEDED,
            member_id,
            source,
            after.astimezone(UTC).isoformat(),
        )
        return tuple(event for event in events if event.by.known_member_id == member_id)

    def explain(self, request_id: str, reader: Requester | None = None) -> str | None:
        """Tell the story of one request in plain English, or return None if there is none.

        ``reader`` is who will read it, so that Mavis can call them "you".
        """
        events = self.events_for(request_id)
        if not events:
            return None
        first = events[0]
        asked = first.at.astimezone()
        who = _describe(first.by, reader)
        lines = [
            f"{who[0].upper()}{who[1:]} asked me to {first.summary} "
            f"at {asked:%H:%M} on {asked.day} {asked:%B %Y}."
        ]
        if how := _HOW_IT_WAS_CHOSEN.get(first.source):
            lines.append(how)
        for before, event in pairwise(events):
            if event.message == before.message:
                continue
            by = "" if event.by == first.by else f", by {_describe(event.by, reader)}"
            stage = event.stage.replace("-", " ").capitalize()
            lines.append(f"{event.at.astimezone():%H:%M:%S} {stage}{by}: {event.message}")
        return "\n".join(lines)

    def _select(self, condition: str, *parameters: str | int) -> tuple[AuditEvent, ...]:
        with self._database.connect() as connection:
            rows = connection.execute(f"SELECT * FROM action_events {condition}", parameters)
            return tuple(
                AuditEvent(
                    row["request_id"],
                    datetime.fromisoformat(row["at"]),
                    Stage(row["stage"]),
                    row["summary"],
                    row["message"],
                    Requester(row["member_id"], row["method"], row["confidence"]),
                    tuple(json.loads(row["steps"])),
                    Source(row["source"] or Source.UNKNOWN),
                )
                for row in rows
            )


def _describe(person: Requester, reader: Requester | None) -> str:
    """Name a person as far as Mavis was sure of them."""
    member_id = person.known_member_id
    if member_id is None:
        return "someone I could not identify"
    is_reader = reader is not None and member_id == reader.known_member_id
    return f"{'you' if is_reader else member_id} ({person.method})"
