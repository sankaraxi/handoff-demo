from datetime import date

from handoff.detect import detect
from handoff.fixers import fix, strip_fences, to_hours, to_iso_date
from handoff.validate import validate
from tests.conftest import VALID

TODAY = date(2030, 1, 7)  # a Monday


def test_detect_json_with_fences():
    fmt, data = detect('```json\n{"a": 1}\n```')
    assert fmt == "json" and data == {"a": 1}


def test_detect_table_and_text():
    fmt, data = detect("| Field | Value |\n|---|---|\n| title | Foo bar baz |\n| tags | a, b |")
    assert fmt == "markdown_table" and data == {"title": "Foo bar baz", "tags": "a, b"}
    assert detect("just some words | with a pipe")[0] == "text"


def test_wide_table():
    fmt, data = detect("| title | priority |\n| --- | --- |\n| Hello world | low |")
    assert data == {"title": "Hello world", "priority": "low"}


def test_strip_fences():
    assert strip_fences("```\nx\n```") == "x"


def test_fix_all():
    out, applied = fix({"Subject": " Printer on fire ", "urgency": "ASAP", "Email": "Jane <j@x.com>",
                        "deadline": "in 2 days", "labels": "bug, ui; #urgent", "effort": "2 days",
                        "junk": 1}, today=TODAY)
    assert out == {"title": "Printer on fire", "priority": "critical", "customer_email": "j@x.com",
                   "due_date": "2030-01-09", "tags": ["bug", "ui", "urgent"], "estimated_hours": 16.0}
    assert any("dropped" in a for a in applied)


def test_dates_and_hours():
    assert to_iso_date("next friday", TODAY) == "2030-01-11"
    assert to_iso_date("Feb 3 2030", TODAY) == "2030-02-03"
    assert to_iso_date("tomorrow", TODAY) == "2030-01-08"
    assert to_iso_date("gibberish", TODAY) is None
    assert to_hours("3.5") == 3.5 and to_hours("90 min") == 1.5 and to_hours("lots") is None


def test_validate_errors():
    assert validate(VALID)[0] == []
    errs, _ = validate({**{k: v for k, v in VALID.items() if k != "due_date"}, "estimated_hours": "2 days"})
    kinds = {e["field"]: e["error_type"] for e in errs}
    assert kinds == {"due_date": "missing", "estimated_hours": "wrong_type"}
    assert set(errs[0]) == {"field", "error_type", "got", "expected"}
    assert validate("nope")[0][0]["error_type"] == "structural"
