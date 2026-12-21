"""Test helpers: a scripted fake LLM so tests are fast and deterministic."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import llm  # noqa: E402


class FakeLLM:
    """Returns queued replies in order (dict -> JSON string); records every prompt."""

    def __init__(self, replies):
        self.replies = list(replies)
        self.prompts = []

    def __call__(self, prompt, system=None, json_mode=False, temperature=0.0):
        self.prompts.append(prompt)
        r = self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
        return r if isinstance(r, str) else json.dumps(r)

    @property
    def calls(self):
        return len(self.prompts)


@pytest.fixture
def fake_llm(monkeypatch):
    """Usage: fake = fake_llm([reply1, reply2, ...]). The last reply repeats."""
    def install(replies):
        fake = FakeLLM(replies)
        monkeypatch.setattr(llm, "complete", fake)
        return fake
    return install


VALID = {
    "title": "Login page crashes on submit",
    "priority": "high",
    "customer_email": "jane@example.com",
    "due_date": "2030-01-31",
    "tags": ["bug", "login"],
    "estimated_hours": 4.5,
}
