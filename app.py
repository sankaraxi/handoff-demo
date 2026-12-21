"""Streamlit UI: watch a message travel Agent A -> handoff layer -> Agent B, stage by stage."""
from __future__ import annotations

import json
import os
from pathlib import Path

import streamlit as st

import graph
import llm
from agents.agent_a import STYLES
from agents import agent_a

st.set_page_config(page_title="Handoff Demo", layout="wide")
SAMPLES = {p.stem.split("_", 1)[1].replace("_", " "): p for p in sorted(Path("samples").glob("*.txt"))}


def card(title: str, status: str = "info"):
    """A bordered container with a coloured heading."""
    box = st.container(border=True)
    icon = {"ok": "🟢", "fail": "🔴", "info": "🔹", "skip": "⚪"}[status]
    box.markdown(f"**{icon} {title}**")
    return box


def show_errors(box, errors: list[dict]):
    for e in errors:
        box.error(f"**{e['field']}** — {e['error_type']} · got `{e['got']!r}` · expected {e['expected']}")


# ---------------- sidebar ----------------
with st.sidebar:
    st.header("Settings")
    os.environ["OLLAMA_MODEL"] = st.text_input("Ollama model", llm.model_name())
    style = st.selectbox("Agent A output format", STYLES, index=1)
    naive = st.toggle("Naive handoff (no layer)")
    choice = st.selectbox("Canned sample", list(SAMPLES))
    st.caption("Edit below or type your own text:")
    text = st.text_area("Input message", SAMPLES[choice].read_text(encoding="utf-8"), height=260,
                        key=f"input_{choice}")
    run_clicked = st.button("Run", type="primary", use_container_width=True)

st.title("Handoff layer demo")
st.caption("Agent A (Intake) → Data Transformation & Validation Layer → Agent B (Ticket). Fully local via Ollama.")

if run_clicked:
    try:
        if naive:
            with st.spinner("Agent A is reading the message (LLM)…"):
                raw = agent_a.run(text, style)
            with st.spinner("Naive handoff: Agent B is trying to read it…"):
                st.session_state["run"] = {"mode": "naive", "raw": raw, **graph.run_naive(raw)}
        else:
            with st.spinner("Agent A + handoff layer running (extract / validate / repair; LLM calls may take a while)…"):
                final = graph.run_pipeline(text, style)
            graph.save_trace(final)
            st.session_state["run"] = {"mode": "layer", "raw": final["raw_output"], "state": final}
    except Exception as exc:  # e.g. Ollama not running
        st.session_state["run"] = {"mode": "error", "error": f"{type(exc).__name__}: {exc}"}

run = st.session_state.get("run")
if not run:
    st.info("Pick a sample and press **Run** in the sidebar.")
    st.stop()

if run["mode"] == "error":
    st.error(f"Could not run: {run['error']}\n\nIs Ollama running (`ollama serve`) and the model pulled?")
    st.stop()

# ---------------- stage cards ----------------
card("1. Agent A raw output", "info").code(run["raw"], language=None)

if run["mode"] == "naive":
    res = run["result"]
    box = card("Naive handoff → Agent B", "fail" if not res["ok"] else "ok")
    if res["ok"]:
        box.success("Accepted (lucky!)")
        box.json(res)
    else:
        box.error("Agent B rejected the raw output — this is why the layer matters.")
        show_errors(box, res["errors"])
    trace = run["trace"]
else:
    s = run["state"]
    card("2. Detected format", "info").markdown(f"`{s['format']}`")

    box = card("3. Deterministic fixes (no LLM)", "ok" if s["fixes"] else "skip")
    if s["fixes"]:
        for f in s["fixes"]:
            box.markdown(f"- {f}")
    else:
        box.caption("No deterministic fixes applied.")

    ext = next(t for t in s["trace"] if t["stage"] == "llm_extract")
    first = s["history"][0]
    box = card("4. Extracted JSON", "skip" if ext["status"] == "skipped" else "info")
    box.caption(ext["detail"])
    box.json(first["candidate"] if first["candidate"] is not None else {})

    for i, h in enumerate(s["history"]):
        ok = not h["errors"]
        box = card(f"5.{i + 1} Validation — {h['label']}", "ok" if ok else "fail")
        if ok:
            box.success("Valid: passed Pydantic and JSON Schema.")
        else:
            show_errors(box, h["errors"])
            if i + 1 < len(s["history"]):
                box.caption("→ re-prompting the LLM with the previous attempt + this exact error list")
                box.json(s["history"][i + 1]["candidate"] or {})

    res = s["result"]
    if res["ok"]:
        card("6. Final validated JSON", "ok").json(res["ticket"])
        box = card("7. Agent B output", "ok")
        box.markdown(f"**Ticket ID:** `{res['ticket_id']}`")
        box.write(res["summary"])
    else:
        box = card("6. Failure report — nothing forwarded to Agent B", "fail")
        box.code(res["report"], language=None)
    trace = s["trace"]

with st.expander("Trace timeline"):
    total = sum(t["duration_ms"] for t in trace) or 1
    for t in trace:
        st.markdown(f"`{t['stage']:<18}` {t['status']:<8} **{t['duration_ms']:.0f} ms** — {t['detail']}")
        st.progress(min(t["duration_ms"] / total, 1.0))
    st.caption(f"Total {total:.0f} ms")
    st.json(trace, expanded=False)
