from unittest.mock import patch

import pytest
from fastapi import HTTPException

from chatbot.api.validate import validate
from chatbot.models.db import Conversation, Qa
from chatbot.models.schemas import ActionIn


def _conv(db, **kw):
    c = Conversation(glpi_user_id=1, question="Q?", answer_proposed="A.",
                     status="proposed", **kw)
    db.add(c)
    db.commit()
    return c


def test_validate_new_answer_goes_to_technician_not_kb(db):
    conv = _conv(db, source="web+llm")
    with patch("chatbot.services.kb.insert") as mock_insert:
        out = validate(ActionIn(conversation_id=conv.id, glpi_user_id=1), db=db)
    assert out.ok
    mock_insert.assert_not_called()
    assert conv.status == "accepted"
    assert conv.review_status == "pending"


def test_validate_kb_answer_increments_counter(db, vec):
    qa = Qa(question="Q", answer="A", embedding=vec, validated_count=0)
    db.add(qa)
    db.flush()
    conv = _conv(db, source="kb", qa_id=qa.id)
    validate(ActionIn(conversation_id=conv.id, glpi_user_id=1), db=db)
    assert qa.validated_count == 1
    assert conv.review_status is None


def test_validate_other_user_is_refused(db):
    conv = _conv(db, source="web+llm")
    with pytest.raises(HTTPException) as e:
        validate(ActionIn(conversation_id=conv.id, glpi_user_id=2), db=db)
    assert e.value.status_code == 404


def test_validate_twice_is_refused(db):
    conv = _conv(db, source="web+llm")
    validate(ActionIn(conversation_id=conv.id, glpi_user_id=1), db=db)
    with pytest.raises(HTTPException) as e:
        validate(ActionIn(conversation_id=conv.id, glpi_user_id=1), db=db)
    assert e.value.status_code == 409
