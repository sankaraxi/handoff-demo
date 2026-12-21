# handoff-demo

A local, single-process multi-agent demo. **Agent A** (Intake) emits messy output in a format of your choice;
**Agent B** (Ticket) accepts *only* a valid `Ticket`. Between them sits a **Data Transformation & Validation Layer**
that detects, fixes, extracts, validates and self-repairs the data before Agent B ever sees it.

100% local: Ollama for the LLM, no cloud APIs, no Docker, no database. Agents exchange an A2A-style envelope
(`task_id, sender, receiver, schema_id, payload, timestamp`) inside one process.

```
agent_a -> detect_format -> deterministic_fix -> llm_extract -> validate --pass--> agent_b -> end
                                                                  |  fail, attempts<3
                                                                  +--> repair --> validate
                                                                  |  fail, attempts>=3
                                                                  +--> failure_report -> end
```

`attempts` counts **repair** re-prompts (max 3), so a hopeless input costs 1 extraction + 3 repairs, then stops.
If deterministic fixes already make the data valid, the LLM extract step is skipped entirely.

Full documentation with screenshots: [docs/index.html](docs/index.html).

## Setup

```bash
ollama pull qwen2.5:7b-instruct          # default model; override with OLLAMA_MODEL
python -m venv .venv && .venv\Scripts\activate    # (source .venv/bin/activate on macOS/Linux)
pip install -r requirements.txt
streamlit run app.py
```

Env vars: `OLLAMA_MODEL` (default `qwen2.5:7b-instruct`), `OLLAMA_HOST` (default `http://localhost:11434`).
Python 3.12+. Traces from UI runs are appended to `runs/trace.jsonl`.

## 5-minute demo script

1. **Naive failure (≈1 min).** Sidebar: sample `clean`, format `loose_json`, toggle **Naive handoff** on, Run.
   Agent A's sloppy JSON goes straight to Agent B → red card listing missing/wrong fields. Try `prose`: Agent B can't even parse it.
2. **Layer success (≈1 min).** Toggle naive off, same sample, Run. Walk the cards: detected `json` → deterministic fixes
   (keys renamed, `urgent` → `high`, `"2 days"` → `16.0`) → validation green → Agent B returns a ticket ID + summary.
   Note in the trace that the LLM extract step was skipped when the fixes alone were enough.
3. **Self-healing retry (≈1.5 min).** Sample `messy prose`, format `prose`. The LLM extraction usually misses or garbles a field;
   the validation card shows the red error list, then the retry card shows the LLM fixing *only* those fields.
   Sample `missing field` shows the honest case: the due date isn't in the input, so the layer refuses to invent one.
4. **Clean give-up (≈1 min).** Sample `hopeless`. After 3 repair attempts you get a readable failure report and
   *nothing* is forwarded to Agent B. Use `prose` or `markdown_table` here: in `loose_json` mode a 7B Agent A sometimes hallucinates a ticket out of nonsense, which the layer cannot detect because the result is schema-valid.
5. **Format switch (≈30 s).** Re-run `clean` with `markdown_table`, then `prose`: same ticket out, different input format in.

## Tests

```bash
python -m pytest -q
```

The LLM is mocked (`tests/conftest.py`), so tests are fast and need no Ollama. They cover: valid JSON passing straight
through with zero retries, a missing field repaired on retry, wrong types (`"2 days"`, `"urgent"`) coerced, markdown tables
converted, garbage failing cleanly after 3 attempts, and Agent B rejecting invalid payloads.

## Layout

```
app.py  graph.py  schemas.py  llm.py  requirements.txt
agents/agent_a.py  agents/agent_b.py
handoff/detect.py  fixers.py  extract.py  validate.py  repair.py
samples/  tests/  docs/ (index.html + images/)
```
