"""Agent B ("Ticket Agent"): accepts ONLY a valid Ticket; adds an ID and an LLM summary."""
from __future__ import annotations

import json
import re
from uuid import uuid4

import llm
from handoff.validate import format_errors, validate


class TicketRejected(Exception):
    """Raised when the payload is not a valid Ticket."""

    def __init__(self, errors: list[dict]):
        self.errors = errors
        super().__init__("Ticket rejected:\n" + format_errors(errors))


def run(envelope: dict) -> dict:
    """Process an envelope. Raises TicketRejected for invalid payloads."""
    payload = envelope["payload"]
    if isinstance(payload, str):  # strict: a string must itself be a JSON object, nothing smarter
        try:
            payload = json.loads(payload)
        except json.JSONDecodeError as exc:
            raise TicketRejected([{"field": "$", "error_type": "structural",
                                   "got": envelope["payload"][:80],
                                   "expected": f"a JSON object (parse error: {exc.msg})"}])
    errors, ticket = validate(payload)
    if errors:
        raise TicketRejected(errors)

    reply = llm.complete(
        "Given this ticket, return JSON with keys 'ticket_id' (format TCK-1234, 4 digits) and "
        "'summary' (one paragraph, 2-3 sentences).\n" + json.dumps(ticket),
        json_mode=True,
    )
    try:
        data = json.loads(reply)
    except json.JSONDecodeError:
        data = {}
    ticket_id = str(data.get("ticket_id", ""))
    if not re.fullmatch(r"TCK-\d{4}", ticket_id):  # don't trust the model for ID format
        ticket_id = f"TCK-{uuid4().int % 9000 + 1000}"
    return {"ticket_id": ticket_id, "summary": str(data.get("summary", "")).strip(), "ticket": ticket}
