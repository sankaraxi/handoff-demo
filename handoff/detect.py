"""Step 1: detect whether Agent A's output is JSON, a markdown table, or plain text."""
from __future__ import annotations

import json
import re

from handoff.fixers import strip_fences

_SEPARATOR = re.compile(r"^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$")


def _cells(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def parse_table(text: str) -> dict | None:
    """Parse a markdown table into a dict, or None if there is none.

    'Field | Value' tables become {field: value}; wide tables use the header as keys of row 1.
    """
    lines = [l for l in text.splitlines() if "|" in l]
    for i in range(len(lines) - 1):
        if _SEPARATOR.match(lines[i + 1]) and "-" in lines[i + 1]:
            header = _cells(lines[i])
            rows = [_cells(l) for l in lines[i + 2:] if not _SEPARATOR.match(l)]
            if not rows:
                return None
            if len(header) == 2 and header[0].lower() in ("field", "key", "name", "property", "attribute"):
                return {r[0]: r[1] for r in rows if len(r) >= 2}
            return dict(zip(header, rows[0]))
    return None


def detect(raw: str) -> tuple[str, dict | None]:
    """Return (format, parsed). format is 'json' | 'markdown_table' | 'text'.

    parsed is the dict for json/table (non-object JSON is returned as-is), else None.
    """
    try:
        parsed = json.loads(strip_fences(raw))
        if isinstance(parsed, list) and len(parsed) == 1 and isinstance(parsed[0], dict):
            parsed = parsed[0]
        return "json", parsed
    except (json.JSONDecodeError, TypeError):
        pass
    table = parse_table(strip_fences(raw))
    if table:
        return "markdown_table", table
    return "text", None
