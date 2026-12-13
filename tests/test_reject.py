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
    m.assert_called_once_with(question="Q?", proposed_answer="A.", user_id=1,
                              user_message=None, history=[])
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


def test_reject_follow_up_sends_thread_to_ticket(db):
    first = _conv(db, "web+llm")
    follow = Conversation(glpi_user_id=1, question="ça ne marche toujours pas",
                          standalone_question="Q? (toujours en panne)", parent_id=first.id,
                          answer_proposed="B.", source="web+llm", status="proposed")
    db.add(follow)
    db.commit()
    with patch("chatbot.services.glpi.create_ticket", return_value=44) as m:
        reject(ActionIn(conversation_id=follow.id, glpi_user_id=1), db=db)
    kw = m.call_args.kwargs
    assert kw["question"] == "Q? (toujours en panne)"
    assert kw["user_message"] == "ça ne marche toujours pas"
    assert kw["history"] == [("Q?", "A.")]


def test_ticket_content_includes_history():
    from chatbot.services import glpi

    with patch.object(glpi._glpi, "create_ticket", return_value=7) as m:
        glpi.create_ticket("Teams <ko>", "B", 1, user_message="toujours pas",
                           history=[("Teams ne marche pas", "Réinstallez")])
    content = m.call_args.kwargs["content"]
    assert "Teams &lt;ko&gt;" in content and "toujours pas" in content
    assert content.index("Réinstallez") < content.index("refusée")
