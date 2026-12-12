from unittest.mock import patch

import pytest
from fastapi import HTTPException

from chatbot.models.db import Conversation, Qa
from chatbot.services import pipeline


def test_ask_returns_kb_answer_and_tracks_conversation(db, vec):
    qa = Qa(question="Q", answer="A", source="manual", embedding=vec)
    db.add(qa)
    db.flush()
    with patch("chatbot.services.kb.search", return_value=[(qa, 0.95)]):
        out = pipeline.ask(db, "Q", glpi_user_id=1)
    assert out.status == "found_in_kb"
    assert out.answer == "A"
    conv = db.get(Conversation, out.conversation_id)
    assert conv.source == "kb" and conv.qa_id == qa.id and conv.status == "proposed"


def test_ask_falls_back_to_web_and_llm(db):
    web = [{"title": "T", "snippet": "S", "url": "http://x"}]
    with patch("chatbot.services.kb.search", side_effect=RuntimeError("embed down")), \
         patch("chatbot.services.web_search.search", return_value=web), \
         patch("chatbot.services.reranker.rerank", side_effect=RuntimeError("down")), \
         patch("chatbot.services.llm.generate", return_value="Réponse IA"):
        out = pipeline.ask(db, "Nouvelle question", glpi_user_id=1)
    assert out.status == "proposed"
    assert out.answer == "Réponse IA"
    assert out.web_sources == ["http://x"]


def test_ask_llm_down_returns_503(db):
    with patch("chatbot.services.kb.search", return_value=[]), \
         patch("chatbot.services.web_search.search", return_value=[]), \
         patch("chatbot.services.llm.generate", side_effect=RuntimeError("down")):
        with pytest.raises(HTTPException) as e:
            pipeline.ask(db, "Q", glpi_user_id=1)
    assert e.value.status_code == 503
