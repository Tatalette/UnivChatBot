from unittest.mock import patch

import pytest
from fastapi import HTTPException

from chatbot.api.kb_admin import delete_kb, list_kb, update_kb
from chatbot.models.db import Conversation, Qa
from chatbot.models.schemas import KbUpdateIn


def _qa(db, vec, q="Wifi eduroam", a="Installer le profil"):
    qa = Qa(question=q, answer=a, embedding=vec)
    db.add(qa)
    db.flush()
    return qa


def test_list_and_search(db, vec):
    a = _qa(db, vec, "Wifi eduroam zzunique")
    _qa(db, vec, "Imprimante")
    page = list_kb(q="ZZUNIQUE", limit=50, offset=0, db=db)
    assert page.total == 1 and page.items[0].qa_id == a.id


def test_update_answer_only_does_not_reembed(db, vec):
    qa = _qa(db, vec)
    with patch("chatbot.api.kb_admin.embed") as emb:
        out = update_kb(qa.id, KbUpdateIn(editor_id=4, answer="Nouvelle"), db=db)
    emb.assert_not_called()
    assert out.answer == "Nouvelle" and out.updated_at is not None


def test_update_question_reembeds(db, vec):
    qa = _qa(db, vec)
    new_vec = [0.2] * len(vec)
    with patch("chatbot.api.kb_admin.embed", return_value=new_vec) as emb:
        update_kb(qa.id, KbUpdateIn(editor_id=4, question="Autre question"), db=db)
    emb.assert_called_once_with("Autre question")
    assert qa.question == "Autre question"


def test_delete_detaches_conversations(db, vec):
    qa = _qa(db, vec)
    conv = Conversation(glpi_user_id=1, question="Q", source="kb", qa_id=qa.id)
    db.add(conv)
    db.commit()
    delete_kb(qa.id, db=db)
    db.expire_all()
    assert db.get(Qa, qa.id) is None
    assert db.get(Conversation, conv.id).qa_id is None
    with pytest.raises(HTTPException):
        delete_kb(qa.id, db=db)
