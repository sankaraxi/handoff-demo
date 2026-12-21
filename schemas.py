"""Shared schemas: the Ticket model Agent B accepts, plus the A2A-style envelope."""
from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Any, Literal
from uuid import uuid4

from pydantic import BaseModel, EmailStr, Field


class Ticket(BaseModel):
    """The only payload Agent B accepts."""

    title: str = Field(min_length=5, max_length=100)
    priority: Literal["low", "medium", "high", "critical"]
    customer_email: EmailStr
    due_date: date  # ISO 8601, e.g. 2025-01-31
    tags: list[str] = Field(min_length=1)
    estimated_hours: float = Field(gt=0)


# JSON Schema exported from the model; used for the 2nd validation pass and in prompts.
TICKET_SCHEMA: dict[str, Any] = Ticket.model_json_schema()
TICKET_FIELDS = list(Ticket.model_fields)


def make_envelope(sender: str, receiver: str, schema_id: str, payload: Any,
                  task_id: str | None = None) -> dict[str, Any]:
    """Build an A2A-style message envelope passed between agents."""
    return {
        "task_id": task_id or uuid4().hex[:8],
        "sender": sender,
        "receiver": receiver,
        "schema_id": schema_id,
        "payload": payload,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
