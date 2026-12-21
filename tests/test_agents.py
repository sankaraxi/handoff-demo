import pytest

import agents.agent_a as agent_a
import agents.agent_b as agent_b
from schemas import make_envelope
from tests.conftest import VALID


def env(payload):
    return make_envelope("x", "ticket_agent", "ticket.v1", payload)


def test_agent_b_accepts_valid(fake_llm):
    fake_llm([{"ticket_id": "TCK-4821", "summary": "Login crashes."}])
    out = agent_b.run(env(VALID))
    assert out["ticket_id"] == "TCK-4821" and out["ticket"]["priority"] == "high"


def test_agent_b_bad_id_replaced(fake_llm):
    fake_llm([{"ticket_id": "banana", "summary": "s"}])
    assert agent_b.run(env(VALID))["ticket_id"].startswith("TCK-")


@pytest.mark.parametrize("payload", [
    {**VALID, "priority": "urgent"},
    {k: v for k, v in VALID.items() if k != "due_date"},
    "Hi, the login page is broken, please fix asap",
    ["not", "an", "object"],
])
def test_agent_b_rejects_invalid(fake_llm, payload):
    fake = fake_llm(["{}"])
    with pytest.raises(agent_b.TicketRejected) as ei:
        agent_b.run(env(payload))
    assert ei.value.errors and fake.calls == 0  # LLM never reached


def test_agent_a_styles(fake_llm):
    fake = fake_llm(["some output"])
    assert agent_a.run("email text", "prose") == "some output"
    with pytest.raises(ValueError):
        agent_a.run("x", "yaml")
    assert agent_a.envelope("o")["receiver"] == "ticket_agent"
