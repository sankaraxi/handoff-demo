import pytest
from pydantic import ValidationError

from schemas import TICKET_SCHEMA, Ticket, make_envelope
from tests.conftest import VALID


def test_valid_ticket():
    assert Ticket(**VALID).priority == "high"


@pytest.mark.parametrize("field,bad", [("title", "hi"), ("priority", "urgent"),
                                       ("customer_email", "nope"), ("tags", []),
                                       ("estimated_hours", 0)])
def test_invalid_ticket(field, bad):
    with pytest.raises(ValidationError):
        Ticket(**{**VALID, field: bad})


def test_schema_and_envelope():
    assert set(TICKET_SCHEMA["required"]) == set(VALID)
    env = make_envelope("a", "b", "ticket.v1", VALID)
    assert {"task_id", "sender", "receiver", "schema_id", "payload", "timestamp"} == set(env)
