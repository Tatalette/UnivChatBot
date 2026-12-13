from unittest.mock import patch

import pytest
from fastapi import HTTPException

from chatbot.models.db import Conversation, Qa
from chatbot.services import pipeline


def test_ask_returns_kb_answer_and_tracks_conversation(db, vec):
    qa = Qa(question="Q", answer="A", source="manual", embedding=vec)
    db.add(qa)
    db.flush()
    with patch("chatbot.services.embeddings.embed", return_value=vec), \
         patch("chatbot.services.kb.search", return_value=[(qa, 0.95)]):
        out = pipeline.ask(db, "Q", glpi_user_id=1)
    assert out.status == "found_in_kb"
    assert out.answer == "A"
    conv = db.get(Conversation, out.conversation_id)
    assert conv.source == "kb" and conv.qa_id == qa.id and conv.status == "proposed"
    assert conv.question_embedding is not None


def test_ask_falls_back_to_web_and_llm(db):
    web = [{"title": "T", "snippet": "S", "url": "http://x"}]
    with patch("chatbot.services.embeddings.embed", side_effect=RuntimeError("embed down")), \
         patch("chatbot.services.web_search.search", return_value=web), \
         patch("chatbot.services.web_pages._fetch_text", return_value=""), \
         patch("chatbot.services.reranker.rerank", side_effect=RuntimeError("down")), \
         patch("chatbot.services.llm.generate", return_value="Réponse IA"):
        out = pipeline.ask(db, "Nouvelle question", glpi_user_id=1)
    assert out.status == "proposed"
    assert out.answer == "Réponse IA"
    assert out.web_sources == ["http://x"]


def test_ask_llm_down_returns_503(db):
    with patch("chatbot.services.embeddings.embed", side_effect=RuntimeError("down")), \
         patch("chatbot.services.web_search.search", return_value=[]), \
         patch("chatbot.services.llm.generate", side_effect=RuntimeError("down")):
        with pytest.raises(HTTPException) as e:
            pipeline.ask(db, "Q", glpi_user_id=1)
    assert e.value.status_code == 503


def test_llm_output_is_plain_text():
    from chatbot.services.llm import _plain_text

    md = "## Étapes\n1. **Vérifiez** le Wi-Fi\n* oubliez le réseau\n- __redémarrez__"
    assert _plain_text(md) == "Étapes\n1. Vérifiez le Wi-Fi\n• oubliez le réseau\n• redémarrez"


class _Q:
    def __init__(self, q):
        self.question, self.answer = q, "A"


def test_match_kb_high_score_skips_llm():
    qa = _Q("x")
    with patch("chatbot.services.llm.choose_kb_entry") as judge:
        assert pipeline._match_kb("x", [(qa, 0.95)]) is qa
    judge.assert_not_called()


def test_match_kb_borderline_asks_llm():
    a, b = _Q("a"), _Q("b")
    with patch("chatbot.services.llm.choose_kb_entry", return_value=1) as judge:
        assert pipeline._match_kb("q", [(a, 0.85), (b, 0.80), (_Q("c"), 0.40)]) is b
    assert len(judge.call_args.args[1]) == 2  # c est sous le seuil candidat


def test_match_kb_llm_says_none_or_fails():
    with patch("chatbot.services.llm.choose_kb_entry", return_value=None):
        assert pipeline._match_kb("q", [(_Q("a"), 0.85)]) is None
    with patch("chatbot.services.llm.choose_kb_entry", side_effect=RuntimeError):
        assert pipeline._match_kb("q", [(_Q("a"), 0.85)]) is None
    assert pipeline._match_kb("q", [(_Q("a"), 0.30)]) is None
