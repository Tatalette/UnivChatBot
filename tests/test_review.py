from unittest.mock import patch

import pytest
from fastapi import HTTPException

from chatbot.api.review import approve, discard, list_pending
from chatbot.models.db import Conversation
from chatbot.models.schemas import ReviewApproveIn, ReviewDiscardIn


def _pending(db, status="accepted"):
    c = Conversation(glpi_user_id=1, question="Q?", answer_proposed="A.",
                     source="web+llm", status=status, review_status="pending")
    db.add(c)
    db.commit()
    return c


def test_list_pending_contains_accepted_and_rejected(db):
    a = _pending(db, "accepted")
    r = _pending(db, "rejected")
    ids = {i.conversation_id for i in list_pending(db=db)}
    assert {a.id, r.id} <= ids


def test_approve_inserts_edited_answer_into_kb(db, vec):
    conv = _pending(db)
    with patch("chatbot.services.kb.embed", return_value=vec):
        out = approve(conv.id, ReviewApproveIn(reviewer_id=5, answer="A corrigée"), db=db)
    assert out.ok
    assert conv.review_status == "approved" and conv.reviewed_by == 5
    from chatbot.models.db import Qa
    qa = db.query(Qa).filter_by(answer="A corrigée").one()
    assert qa.question == "Q?" and qa.reviewed_by == 5


def test_discard_then_approve_is_refused(db):
    conv = _pending(db)
    discard(conv.id, ReviewDiscardIn(reviewer_id=5), db=db)
    assert conv.review_status == "discarded"
    with pytest.raises(HTTPException) as e:
        approve(conv.id, ReviewApproveIn(reviewer_id=5), db=db)
    assert e.value.status_code == 409
