from unittest.mock import patch

from chatbot.api.reject import reject
from chatbot.models.db import Conversation
from chatbot.models.schemas import ActionIn


def _conv(db, source):
    c = Conversation(glpi_user_id=1, question="Q?", answer_proposed="A.",
                     source=source, status="proposed")
    db.add(c)
    db.commit()
    return c


def test_reject_new_answer_creates_ticket_and_review(db):
    conv = _conv(db, "web+llm")
    with patch("chatbot.services.glpi.create_ticket", return_value=42) as m:
        out = reject(ActionIn(conversation_id=conv.id, glpi_user_id=1), db=db)
    m.assert_called_once_with(question="Q?", proposed_answer="A.", user_id=1)
    assert out.ticket_id == 42
    assert conv.status == "rejected"
    assert conv.glpi_ticket_id == 42
    assert conv.review_status == "pending"


def test_reject_kb_answer_creates_ticket_only(db):
    conv = _conv(db, "kb")
    with patch("chatbot.services.glpi.create_ticket", return_value=43):
        reject(ActionIn(conversation_id=conv.id, glpi_user_id=1), db=db)
    assert conv.status == "rejected"
    assert conv.review_status is None
