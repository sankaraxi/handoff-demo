"""Agent A ("Intake Agent"): turns messy input into a ticket-like description in a chosen style."""
from __future__ import annotations

import llm
from schemas import make_envelope

STYLES = ("prose", "loose_json", "markdown_table")

_STYLE_PROMPTS = {
    "prose": "Write a short plain-English paragraph describing the ticket. No JSON, no tables.",
    "loose_json": (
        "Output a JSON object, but make it deliberately IMPERFECT as a sloppy integration would: "
        "use wrong key names (e.g. 'subject', 'urgency', 'email', 'deadline', 'labels', 'effort'), "
        "put numbers in strings (e.g. '3 hours'), and leave one field out. JSON only."
    ),
    "markdown_table": "Output a markdown table with columns Field | Value, one row per detail.",
}

_SYSTEM = (
    "You are the Intake Agent. Read the user's message (a support email, meeting notes, ...) and "
    "extract a support ticket: title, priority, customer email, due date, tags, estimated hours. "
    "Only use facts present in the input; never invent values. If a detail is absent, omit it."
)


def run(raw_input: str, style: str) -> str:
    """Return Agent A's raw (unvalidated) output in the requested style."""
    if style not in STYLES:
        raise ValueError(f"unknown style {style!r}; choose from {STYLES}")
    prompt = f"{_STYLE_PROMPTS[style]}\n\nInput:\n{raw_input}"
    return llm.complete(prompt, system=_SYSTEM, json_mode=(style == "loose_json")).strip()


def envelope(raw_output: str, task_id: str | None = None) -> dict:
    """Wrap Agent A's output as an A2A-style message addressed to Agent B."""
    return make_envelope("intake_agent", "ticket_agent", "intake.raw", raw_output, task_id)
