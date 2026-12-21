"""Step 2: deterministic fixes that run BEFORE any LLM call. Each fix is logged."""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta
from typing import Any

from dateutil import parser as dateparser
from dateutil.relativedelta import relativedelta

from schemas import TICKET_FIELDS

KEY_ALIASES = {
    "email": "customer_email", "e_mail": "customer_email", "customer": "customer_email",
    "contact": "customer_email", "contact_email": "customer_email", "from": "customer_email",
    "user_email": "customer_email", "requester_email": "customer_email",
    "subject": "title", "summary": "title", "name": "title", "issue": "title", "headline": "title",
    "urgency": "priority", "severity": "priority", "prio": "priority", "importance": "priority",
    "deadline": "due_date", "due": "due_date", "due_by": "due_date", "duedate": "due_date",
    "labels": "tags", "tag": "tags", "categories": "tags", "keywords": "tags",
    "hours": "estimated_hours", "effort": "estimated_hours", "estimate": "estimated_hours",
    "estimated_effort": "estimated_hours", "est_hours": "estimated_hours", "time_estimate": "estimated_hours",
}

PRIORITY_SYNONYMS = {
    "low": "low", "minor": "low", "trivial": "low", "p4": "low", "p3": "low", "whenever": "low",
    "medium": "medium", "normal": "medium", "med": "medium", "moderate": "medium", "p2": "medium",
    "high": "high", "urgent": "high", "important": "high", "major": "high", "p1": "high",
    "critical": "critical", "asap": "critical", "blocker": "critical", "emergency": "critical",
    "p0": "critical", "immediately": "critical", "showstopper": "critical",
}

_HOURS_PER_UNIT = {"h": 1, "hr": 1, "hrs": 1, "hour": 1, "hours": 1, "m": 1 / 60, "min": 1 / 60,
                   "mins": 1 / 60, "minute": 1 / 60, "minutes": 1 / 60,
                   "d": 8, "day": 8, "days": 8, "w": 40, "wk": 40, "week": 40, "weeks": 40}
_WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]


def strip_fences(text: str) -> str:
    """Remove ``` / ```json code fences around a block of text."""
    t = text.strip()
    m = re.search(r"```[a-zA-Z]*\s*\n?(.*?)```", t, re.DOTALL)
    return m.group(1).strip() if m else t


def normalise_key(key: str) -> str:
    """'Due Date' -> 'due_date' -> canonical field name via aliases."""
    k = re.sub(r"[\s\-]+", "_", str(key).strip().lower())
    return KEY_ALIASES.get(k, k)


def to_hours(value: Any) -> float | None:
    """'3', '2.5 hrs', '2 days' -> hours (a day counts as 8h). None if not understood."""
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    m = re.fullmatch(r"\s*~?(\d+(?:\.\d+)?)\s*([a-zA-Z]*)\s*", str(value))
    if not m:
        return None
    unit = m.group(2).lower()
    if unit and unit not in _HOURS_PER_UNIT:
        return None
    return float(m.group(1)) * _HOURS_PER_UNIT.get(unit, 1)


def to_iso_date(value: Any, today: date | None = None) -> str | None:
    """Parse ISO, natural ('Jan 5 2030', 'next friday'), or relative ('in 3 days') dates."""
    today = today or date.today()
    s = str(value).strip().lower()
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", s):
        return s
    simple = {"today": 0, "tomorrow": 1, "yesterday": -1, "eod": 0, "end of week": (4 - today.weekday()) % 7}
    if s in simple:
        return (today + timedelta(days=simple[s])).isoformat()
    m = re.fullmatch(r"(?:in\s+)?(\d+)\s*(day|days|week|weeks|month|months)(?:\s+from now)?", s)
    if m:
        n, unit = int(m.group(1)), m.group(2).rstrip("s")
        return (today + relativedelta(**{unit + "s": n})).isoformat()
    m = re.fullmatch(r"(?:next|this|on)?\s*(" + "|".join(_WEEKDAYS) + ")", s)
    if m:
        delta = (_WEEKDAYS.index(m.group(1)) - today.weekday()) % 7 or 7
        return (today + timedelta(days=delta)).isoformat()
    try:
        return dateparser.parse(s, default=datetime(today.year, today.month, today.day)).date().isoformat()
    except (ValueError, OverflowError):
        return None


def split_tags(value: Any) -> list[str]:
    """'bug, login; ui' -> ['bug','login','ui']. Lists are cleaned element-wise."""
    items = re.split(r"[,;|]", value) if isinstance(value, str) else list(value)
    return [str(t).strip().lstrip("#") for t in items if str(t).strip()]


def fix(data: dict, today: date | None = None) -> tuple[dict, list[str]]:
    """Apply all deterministic fixes. Returns (fixed_copy, human-readable list of fixes)."""
    applied: list[str] = []
    out: dict[str, Any] = {}

    for key, value in data.items():  # 1. key aliases; drop unknown keys
        canon = normalise_key(key)
        if canon not in TICKET_FIELDS:
            applied.append(f"dropped unknown key '{key}'")
            continue
        if canon != key:
            applied.append(f"renamed key '{key}' -> '{canon}'")
        out.setdefault(canon, value)

    def change(field: str, new: Any, note: str) -> None:
        applied.append(f"{field}: {note}")
        out[field] = new

    if isinstance(out.get("title"), str) and out["title"] != out["title"].strip():
        change("title", out["title"].strip(), "trimmed whitespace")

    if isinstance(out.get("customer_email"), str):
        e = re.sub(r"^mailto:", "", out["customer_email"].strip(), flags=re.I)
        m = re.search(r"<([^>]+)>", e)  # "Jane <jane@x.com>"
        e = (m.group(1) if m else e).strip()
        if e != out["customer_email"]:
            change("customer_email", e, f"cleaned {out['customer_email']!r} -> {e!r}")

    if isinstance(out.get("priority"), str):
        mapped = PRIORITY_SYNONYMS.get(out["priority"].strip().lower())
        if mapped and mapped != out["priority"]:
            change("priority", mapped, f"mapped {out['priority']!r} -> {mapped!r}")

    if "estimated_hours" in out and not isinstance(out["estimated_hours"], float):
        hours = to_hours(out["estimated_hours"])
        if hours is not None:
            change("estimated_hours", hours, f"coerced {out['estimated_hours']!r} -> {hours}")

    if isinstance(out.get("due_date"), str):
        iso = to_iso_date(out["due_date"], today)
        if iso and iso != out["due_date"]:
            change("due_date", iso, f"parsed {out['due_date']!r} -> {iso}")

    if "tags" in out and (isinstance(out["tags"], str) or isinstance(out["tags"], list)):
        tags = split_tags(out["tags"])
        if tags != out["tags"]:
            change("tags", tags, f"normalised {out['tags']!r} -> {tags}")

    return out, applied
