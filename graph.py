"""LangGraph pipeline: agent_a -> detect -> fix -> extract -> validate -> (repair loop) -> agent_b."""
from __future__ import annotations

import functools
import json
import time
from pathlib import Path
from typing import Any, TypedDict

from langgraph.graph import END, StateGraph

from agents import agent_a, agent_b
from handoff.detect import detect
from handoff.extract import extract
from handoff.fixers import fix
from handoff.repair import MAX_ATTEMPTS, failure_report, repair
from handoff.validate import validate

TRACE_FILE = Path(__file__).parent / "runs" / "trace.jsonl"


class State(TypedDict, total=False):
    raw_input: str
    a_style: str
    raw_output: str       # Agent A output (set it up front to skip Agent A)
    format: str           # json | markdown_table | text
    candidate: Any        # current working payload
    errors: list          # [{field, error_type, got, expected}]
    attempts: int         # repair attempts used so far
    trace: list           # [{stage, status, duration_ms, detail}]
    result: dict
    fixes: list           # deterministic fixes applied (for the UI)
    history: list         # one entry per validation: {label, candidate, errors}


def stage(name: str):
    """Decorator: time a node, and append a trace entry. Node returns (updates, status, detail)."""
    def deco(fn):
        @functools.wraps(fn)
        def wrapper(state: State) -> dict:
            t0 = time.perf_counter()
            updates, status, detail = fn(state)
            ms = round((time.perf_counter() - t0) * 1000, 1)
            entry = {"stage": name, "status": status, "duration_ms": ms, "detail": detail}
            return {**updates, "trace": [*state.get("trace", []), entry]}
        return wrapper
    return deco


@stage("agent_a")
def n_agent_a(s: State):
    if s.get("raw_output"):
        return {}, "skipped", "raw_output supplied"
    out = agent_a.run(s["raw_input"], s.get("a_style", "prose"))
    return {"raw_output": out}, "ok", f"style={s.get('a_style', 'prose')}, {len(out)} chars"


@stage("detect_format")
def n_detect(s: State):
    fmt, parsed = detect(s["raw_output"])
    return {"format": fmt, "candidate": parsed}, "ok", fmt


@stage("deterministic_fix")
def n_fix(s: State):
    cand = s.get("candidate")
    if not isinstance(cand, dict):
        return {"fixes": []}, "skipped", "nothing structured to fix"
    fixed, applied = fix(cand)
    return {"candidate": fixed, "fixes": applied}, "ok", f"{len(applied)} fix(es)"


@stage("llm_extract")
def n_extract(s: State):
    cand = s.get("candidate")
    if isinstance(cand, dict) and not validate(cand)[0]:
        return {}, "skipped", "deterministic fixes were enough - no LLM call"
    got = extract(s["raw_output"], cand if isinstance(cand, dict) else None)
    if got is None:
        return {"candidate": None}, "error", "LLM did not return a JSON object"
    fixed, applied = fix(got)  # clean up LLM output deterministically too
    return {"candidate": fixed, "fixes": [*s.get("fixes", []), *applied]}, "ok", "JSON extracted"


@stage("validate")
def n_validate(s: State):
    errors, normalised = validate(s.get("candidate"))
    n = s.get("attempts", 0)
    label = "initial extraction" if n == 0 else f"repair attempt {n}"
    history = [*s.get("history", []), {"label": label, "candidate": s.get("candidate"), "errors": errors}]
    updates = {"errors": errors, "history": history}
    if not errors:
        updates["candidate"] = normalised
    return updates, ("ok" if not errors else "fail"), f"{len(errors)} error(s)"


@stage("repair")
def n_repair(s: State):
    attempt = s.get("attempts", 0) + 1
    got = repair(s["raw_output"], s.get("candidate"), s["errors"])
    fixed = fix(got)[0] if got is not None else None
    return {"candidate": fixed, "attempts": attempt}, "ok", f"attempt {attempt}/{MAX_ATTEMPTS}"


@stage("agent_b")
def n_agent_b(s: State):
    env = agent_a.envelope(json.dumps(s["candidate"]))
    env["payload"], env["schema_id"] = s["candidate"], "ticket.v1"
    try:
        return {"result": {"ok": True, **agent_b.run(env)}}, "ok", "ticket created"
    except agent_b.TicketRejected as exc:  # should never happen after validation
        return {"result": {"ok": False, "report": str(exc), "errors": exc.errors}}, "fail", "rejected"


@stage("failure_report")
def n_failure(s: State):
    report = failure_report(s["errors"], s.get("attempts", 0))
    return {"result": {"ok": False, "report": report, "errors": s["errors"]}}, "fail", "gave up"


def route(s: State) -> str:
    """After validation: pass -> agent_b; fail -> repair until MAX_ATTEMPTS, then give up."""
    if not s["errors"]:
        return "agent_b"
    return "repair" if s.get("attempts", 0) < MAX_ATTEMPTS else "failure_report"


def build_graph():
    g = StateGraph(State)
    for name, fn in [("agent_a", n_agent_a), ("detect_format", n_detect), ("deterministic_fix", n_fix),
                     ("llm_extract", n_extract), ("validate", n_validate), ("repair", n_repair),
                     ("agent_b", n_agent_b), ("failure_report", n_failure)]:
        g.add_node(name, fn)
    g.set_entry_point("agent_a")
    for a, b in [("agent_a", "detect_format"), ("detect_format", "deterministic_fix"),
                 ("deterministic_fix", "llm_extract"), ("llm_extract", "validate"),
                 ("repair", "validate"), ("agent_b", END), ("failure_report", END)]:
        g.add_edge(a, b)
    g.add_conditional_edges("validate", route, ["agent_b", "repair", "failure_report"])
    return g.compile()


GRAPH = build_graph()


def initial_state(raw_input: str, a_style: str, raw_output: str | None = None) -> State:
    s: State = {"raw_input": raw_input, "a_style": a_style, "attempts": 0, "trace": [],
                "errors": [], "history": [], "fixes": []}
    if raw_output:
        s["raw_output"] = raw_output
    return s


def run_pipeline(raw_input: str, a_style: str, raw_output: str | None = None) -> State:
    """Run the full layer and return the final state."""
    return GRAPH.invoke(initial_state(raw_input, a_style, raw_output))


def run_naive(raw_output: str) -> dict:
    """Naive handoff: Agent A's raw output goes straight to Agent B, no layer."""
    t0 = time.perf_counter()
    env = agent_a.envelope(raw_output)
    try:
        result, status = {"ok": True, **agent_b.run(env)}, "ok"
    except agent_b.TicketRejected as exc:
        result, status = {"ok": False, "report": str(exc), "errors": exc.errors}, "fail"
    ms = round((time.perf_counter() - t0) * 1000, 1)
    return {"result": result, "trace": [{"stage": "agent_b (naive)", "status": status,
                                          "duration_ms": ms, "detail": "no handoff layer"}]}


def save_trace(state: dict, path: Path = TRACE_FILE) -> None:
    """Append one run's trace to runs/trace.jsonl (best-effort)."""
    try:
        path.parent.mkdir(exist_ok=True)
        with path.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"ts": time.time(), "trace": state.get("trace", []),
                                "ok": state.get("result", {}).get("ok")}, default=str) + "\n")
    except OSError:
        pass
