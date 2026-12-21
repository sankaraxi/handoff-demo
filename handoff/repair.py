"""Step 5: self-healing. Re-prompt the LLM with the previous attempt and the exact error list."""
from __future__ import annotations

import json

import llm
from handoff.extract import SYSTEM, parse_json_reply
from handoff.validate import format_errors
from schemas import TICKET_SCHEMA

MAX_ATTEMPTS = 3


def repair(raw_output: str, previous: dict | None, errors: list[dict]) -> dict | None:
    """Ask the LLM to fix ONLY the failing fields. Returns a new candidate (or None)."""
    prompt = (
        f"Target JSON Schema:\n{json.dumps(TICKET_SCHEMA)}\n\n"
        f"Original input:\n{raw_output}\n\n"
        f"Previous attempt:\n{json.dumps(previous)}\n\n"
        f"It failed validation with these errors:\n{format_errors(errors)}\n\n"
        "Fix ONLY these fields and keep every other field unchanged. "
        "If the original input does not contain the information, leave the field out - do not invent it. "
        "Output the full corrected JSON object only."
    )
    return parse_json_reply(llm.complete(prompt, system=SYSTEM, json_mode=True))


def failure_report(errors: list[dict], attempts: int) -> str:
    """Readable give-up message; nothing is forwarded to Agent B."""
    return (
        f"Handoff FAILED after {attempts} attempt(s). Nothing was sent to the Ticket Agent.\n"
        f"Unresolved problems:\n{format_errors(errors)}\n"
        "Fix the source input (or Agent A's output) and try again."
    )
