import json

import graph
from tests.conftest import VALID

SUMMARY = {"ticket_id": "TCK-1234", "summary": "A summary."}


def stages(state):
    return [t["stage"] for t in state["trace"]]


def test_valid_json_passes_straight_through(fake_llm):
    fake = fake_llm([SUMMARY])  # only Agent B's call
    s = graph.run_pipeline("x", "loose_json", raw_output=json.dumps(VALID))
    assert s["result"]["ok"] and s["attempts"] == 0
    assert "repair" not in stages(s)
    assert fake.calls == 1  # Agent B summary only: no extract/repair calls


def test_missing_field_repaired_on_retry(fake_llm):
    no_date = {k: v for k, v in VALID.items() if k != "due_date"}
    fake = fake_llm([no_date, VALID, SUMMARY])  # extract (incomplete) -> repair -> agent B
    s = graph.run_pipeline("email text", "prose", raw_output="Jane says login is broken, due Jan 31")
    assert s["result"]["ok"] and s["attempts"] == 1
    assert s["history"][0]["errors"][0]["error_type"] == "missing"
    assert "due_date" in fake.prompts[1] and "Fix ONLY" in fake.prompts[1]  # repair got exact errors


def test_wrong_types_are_coerced_without_llm(fake_llm):
    fake = fake_llm([SUMMARY])
    loose = {"subject": "Login page crashes", "urgency": "urgent", "email": "jane@example.com",
             "deadline": "2030-01-31", "labels": "bug, login", "effort": "2 days"}
    s = graph.run_pipeline("x", "loose_json", raw_output=json.dumps(loose))
    assert s["result"]["ok"] and s["candidate"]["priority"] == "high"
    assert s["candidate"]["estimated_hours"] == 16.0 and s["candidate"]["tags"] == ["bug", "login"]
    assert fake.calls == 1 and s["fixes"]


def test_markdown_table_converted(fake_llm):
    fake_llm([SUMMARY])
    table = ("| Field | Value |\n|---|---|\n| Title | Login page crashes |\n| Priority | urgent |\n"
             "| Email | jane@example.com |\n| Due | 2030-01-31 |\n| Tags | bug, login |\n| Hours | 3 |")
    s = graph.run_pipeline("x", "markdown_table", raw_output=table)
    assert s["format"] == "markdown_table" and s["result"]["ok"]
    assert s["candidate"]["customer_email"] == "jane@example.com"


def test_garbage_fails_cleanly_after_3_attempts(fake_llm):
    fake = fake_llm([{}])  # LLM never finds anything
    s = graph.run_pipeline("x", "prose", raw_output="asdf qwerty lorem ipsum")
    assert s["format"] == "text" and not s["result"]["ok"] and s["attempts"] == 3
    assert fake.calls == 4  # 1 extract + 3 repairs, and Agent B never called
    assert "agent_b" not in stages(s) and stages(s)[-1] == "failure_report"
    assert "FAILED after 3 attempt" in s["result"]["report"] and "title" in s["result"]["report"]


def test_non_json_llm_reply_is_handled(fake_llm):
    fake_llm(["I cannot help with that"])
    s = graph.run_pipeline("x", "prose", raw_output="blah")
    assert not s["result"]["ok"] and s["errors"][0]["error_type"] == "structural"


def test_naive_handoff_fails(fake_llm):
    fake = fake_llm([SUMMARY])
    out = graph.run_naive('{"subject": "Login", "urgency": "urgent"}')
    assert not out["result"]["ok"] and fake.calls == 0
    assert not graph.run_naive("plain prose")["result"]["ok"]
