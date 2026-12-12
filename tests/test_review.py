from unittest.mock import patch

import pytest
from fastapi import HTTPException

from chatbot.api.review import approve, count_pending, discard, list_pending
from chatbot.models.db import Conversation, Qa
from chatbot.models.schemas import ReviewApproveIn, ReviewDiscardIn


def _vec(dim, hot):
    v = [0.0] * dim
    v[hot] = 1.0
    return v


def _pending(db, question="Q?", status="accepted", emb=None, **kw):
    c = Conversation(glpi_user_id=1, question=question, answer_proposed="A.",
                     source=kw.pop("source", "web+llm"), status=status,
                     review_status="pending", question_embedding=emb, **kw)
    db.add(c)
    db.commit()
    return c


def test_list_pending_contains_accepted_and_rejected(db):
    a = _pending(db, status="accepted")
    r = _pending(db, status="rejected")
    ids = {i.conversation_id for i in list_pending(db=db)}
    assert {a.id, r.id} <= ids
    assert count_pending(db=db)["pending"] >= 2


def test_list_pending_groups_similar_and_finds_closest_kb(db, vec):
    dim = len(vec)
    qa = Qa(question="VPN KO", answer="Relancer", embedding=_vec(dim, 0))
    db.add(qa)
    db.flush()
    a = _pending(db, "VPN ne marche pas", emb=_vec(dim, 0))
    b = _pending(db, "VPN en panne", emb=_vec(dim, 0))
    c = _pending(db, "Imprimante", emb=_vec(dim, 1))
    items = {i.conversation_id: i for i in list_pending(db=db)}
    assert [s.conversation_id for s in items[a.id].similar] == [b.id]
    assert items[c.id].similar == []
    assert items[a.id].closest_kb.qa_id == qa.id
    assert items[c.id].closest_kb is None or items[c.id].closest_kb.qa_id != qa.id


def test_technician_solutions_listed_first(db):
    _pending(db, "sans solution")
    t = _pending(db, "avec solution", technician_solution="Faire X")
    assert list_pending(db=db)[0].conversation_id == t.id


def test_approve_inserts_edited_answer_into_kb(db, vec):
    conv = _pending(db)
    with patch("chatbot.services.kb.embed", return_value=vec):
        out = approve(conv.id, ReviewApproveIn(reviewer_id=5, answer="A corrigée"), db=db)
    assert out.ok
    assert conv.review_status == "approved" and conv.reviewed_by == 5
    qa = db.query(Qa).filter_by(answer="A corrigée").one()
    assert qa.question == "Q?" and qa.reviewed_by == 5 and qa.source == "web+llm"


def test_approve_defaults_to_technician_solution(db, vec):
    conv = _pending(db, technician_solution="Solution du tech")
    with patch("chatbot.services.kb.embed", return_value=vec):
        approve(conv.id, ReviewApproveIn(reviewer_id=5), db=db)
    qa = db.query(Qa).filter_by(answer="Solution du tech").one()
    assert qa.source == "ticket"


def test_approve_replace_existing_and_merge_similar(db, vec):
    qa = Qa(question="Vieille Q", answer="Vieille R", embedding=vec)
    db.add(qa)
    db.flush()
    conv = _pending(db, source="kb", qa_id=qa.id, technician_solution="Nouvelle R")
    other = _pending(db, "même problème")
    out = approve(conv.id, ReviewApproveIn(reviewer_id=5, replace_qa_id=qa.id,
                                           also_close=[other.id]), db=db)
    assert "mise à jour" in out.message
    assert qa.answer == "Nouvelle R" and qa.question == "Vieille Q" and qa.updated_at
    assert other.review_status == "merged" and other.merged_into == conv.id


def test_discard_with_similar_then_approve_is_refused(db):
    conv = _pending(db)
    other = _pending(db)
    discard(conv.id, ReviewDiscardIn(reviewer_id=5, also_close=[other.id]), db=db)
    assert conv.review_status == "discarded" and other.review_status == "discarded"
    with pytest.raises(HTTPException) as e:
        approve(conv.id, ReviewApproveIn(reviewer_id=5), db=db)
    assert e.value.status_code == 409
