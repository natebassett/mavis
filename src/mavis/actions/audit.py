"""A permanent record of every action: what was asked, by whom, what was decided and why."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from mavis.actions.contracts import Action, Stage
from mavis.capabilities import Requester
from mavis.database import Database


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


class AuditTrail:
    """Adds and reads events. It has no way to change or delete one."""

    def __init__(self, database: Database) -> None:
        self._database = database

    def record(self, action: Action, by: Requester) -> None:
        """Save the stage an action has reached."""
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
                "member_id, method, confidence) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    action.request.request_id,
                    action.at.isoformat(),
                    action.stage,
                    action.summary,
                    action.message,
                    # Anything unusual a future capability uses is saved as text, not refused.
                    json.dumps(steps, default=str),
                    by.member_id,
                    by.method,
                    by.confidence,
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

    def explain(self, request_id: str) -> str | None:
        """Tell the story of one request in plain English, or return None if there is none."""
        events = self.events_for(request_id)
        if not events:
            return None
        first = events[0]
        asked = first.at.astimezone()
        who = _describe(first.by)
        lines = [
            f"{who[0].upper()}{who[1:]} asked me to {first.summary} "
            f"at {asked:%H:%M} on {asked.day} {asked:%B %Y}."
        ]
        for event in events:
            if event.stage is Stage.PLANNED:
                continue
            by = "" if event.by == first.by else f", by {_describe(event.by)}"
            stage = event.stage.replace("-", " ").capitalize()
            lines.append(f"{event.at.astimezone():%H:%M:%S} {stage}{by}: {event.message}")
        return "\n".join(lines)

    def _select(self, condition: str, parameter: str | int) -> tuple[AuditEvent, ...]:
        with self._database.connect() as connection:
            rows = connection.execute(f"SELECT * FROM action_events {condition}", (parameter,))
            return tuple(
                AuditEvent(
                    row["request_id"],
                    datetime.fromisoformat(row["at"]),
                    Stage(row["stage"]),
                    row["summary"],
                    row["message"],
                    Requester(row["member_id"], row["method"], row["confidence"]),
                    tuple(json.loads(row["steps"])),
                )
                for row in rows
            )


def _describe(person: Requester) -> str:
    """Name a person as far as Mavis was sure of them."""
    if person.known_member_id is None:
        return "someone I could not identify"
    return f"{person.known_member_id} ({person.method})"
