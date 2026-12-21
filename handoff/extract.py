"""Step 3: LLM extraction/transform into the target schema (JSON mode, temperature 0)."""
from __future__ import annotations

import json
from datetime import date

import llm
from handoff.fixers import strip_fences
from schemas import TICKET_SCHEMA

SYSTEM = (
    "You convert messy text into a JSON object matching a JSON Schema. Reply with JSON only. "
    "Use ONLY information present in the input. If a field is not in the input, OMIT it - "
    "never guess or invent values (especially emails and dates). "
    "Do NOT do date arithmetic: if the due date is a phrase like 'next friday' or 'in 3 days', copy that phrase verbatim."
)

FEW_SHOT_IN = ("Subject: checkout broken!! Cust: bob@shop.io says card payments fail. "
               "Need fix by 2030-03-01, maybe 6 hrs. tags payments, checkout. super urgent")
FEW_SHOT_OUT = {
    "title": "Card payments fail at checkout", "priority": "high",
    "customer_email": "bob@shop.io", "due_date": "2030-03-01",
    "tags": ["payments", "checkout"], "estimated_hours": 6.0,
}


def parse_json_reply(reply: str) -> dict | None:
    """Parse an LLM reply as a JSON object; None if it isn't one."""
    try:
        data = json.loads(strip_fences(reply))
    except json.JSONDecodeError:
        return None
    return data if isinstance(data, dict) else None


def build_prompt(raw_output: str, partial: dict | None = None) -> str:
    """Prompt = schema + one few-shot example + raw output (+ already-fixed fields)."""
    hint = ""
    if partial:
        hint = f"\nFields already normalised (keep them): {json.dumps(partial)}\n"
    return (
        f"Today is {date.today().isoformat()}. Absolute dates must be ISO 8601 (YYYY-MM-DD).\n"
        f"Target JSON Schema:\n{json.dumps(TICKET_SCHEMA)}\n\n"
        f"Example input:\n{FEW_SHOT_IN}\nExample output:\n{json.dumps(FEW_SHOT_OUT)}\n"
        f"{hint}\nInput:\n{raw_output}\n\nOutput JSON:"
    )


def extract(raw_output: str, partial: dict | None = None) -> dict | None:
    """Ask the LLM for a candidate ticket dict (None if the reply was not a JSON object)."""
    return parse_json_reply(llm.complete(build_prompt(raw_output, partial), system=SYSTEM, json_mode=True))
