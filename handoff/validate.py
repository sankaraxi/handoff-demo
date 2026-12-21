"""Step 4: validate a candidate with Pydantic, then with the exported JSON Schema."""
from __future__ import annotations

from typing import Any

from jsonschema import Draft202012Validator
from pydantic import ValidationError

from schemas import TICKET_SCHEMA, Ticket

_SCHEMA_VALIDATOR = Draft202012Validator(TICKET_SCHEMA)


def expected_for(field: str) -> str:
    """Human-readable description of what a field should look like."""
    p = TICKET_SCHEMA["properties"].get(field)
    if p is None:
        return "one of: " + ", ".join(TICKET_SCHEMA["properties"])
    if "enum" in p:
        return "one of " + ", ".join(p["enum"])
    parts = [p.get("type", "string")]
    if p.get("format"):
        parts.append(f"format {p['format']}")
    if "minLength" in p or "maxLength" in p:
        parts.append(f"{p.get('minLength', 0)}-{p.get('maxLength', '*')} chars")
    if "minItems" in p:
        parts.append(f"at least {p['minItems']} item(s)")
    if "exclusiveMinimum" in p:
        parts.append(f"> {p['exclusiveMinimum']}")
    return ", ".join(parts)


def _kind(pyd_type: str) -> str:
    """Collapse Pydantic error types into missing / wrong_type / invalid_value."""
    if pyd_type == "missing":
        return "missing"
    if pyd_type.endswith(("_type", "_parsing")) or pyd_type in ("date_from_datetime_inexact",):
        return "wrong_type"
    return "invalid_value"


def _err(field: str, error_type: str, got: Any, expected: str) -> dict:
    return {"field": field, "error_type": error_type, "got": got, "expected": expected}


def validate(candidate: Any) -> tuple[list[dict], dict | None]:
    """Return (errors, normalised_payload). Errors empty means the payload is valid."""
    if not isinstance(candidate, dict):
        return [_err("$", "structural", type(candidate).__name__,
                     "a JSON object with the ticket fields")], None

    # Pass 1: Pydantic (coerces harmless things like "3.5" -> 3.5).
    try:
        ticket = Ticket.model_validate(candidate)
    except ValidationError as exc:
        errors = []
        for e in exc.errors():
            field = str(e["loc"][0]) if e["loc"] else "$"
            got = None if e["type"] == "missing" else e.get("input")
            errors.append(_err(field, _kind(e["type"]), got, expected_for(field)))
        return errors, None

    # Pass 2: JSON Schema on the normalised payload (what Agent B will actually receive).
    payload = ticket.model_dump(mode="json")
    errors = [
        _err(".".join(map(str, e.path)) or "$", "structural" if not e.path else "invalid_value",
             e.instance, e.message)
        for e in _SCHEMA_VALIDATOR.iter_errors(payload)
    ]
    return errors, (None if errors else payload)


def format_errors(errors: list[dict]) -> str:
    """Readable multi-line error list."""
    return "\n".join(
        f"- {e['field']}: {e['error_type']} (got {e['got']!r}, expected {e['expected']})"
        for e in errors
    )
