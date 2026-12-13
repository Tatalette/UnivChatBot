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


def _turn(db, question, answer, user=1, parent=None, qa=None):
    c = Conversation(glpi_user_id=user, question=question, answer_proposed=answer,
                     source="kb" if qa else "web+llm", qa_id=qa.id if qa else None,
                     parent_id=parent.id if parent else None, status="proposed")
    db.add(c)
    db.commit()  # comme en vrai : le tour précédent est déjà enregistré
    return c


def test_small_talk_answers_without_search(db):
    with patch("chatbot.services.embeddings.embed") as embed, \
         patch("chatbot.services.web_search.search") as search:
        out = pipeline.ask(db, "Bonjour !", glpi_user_id=1)
    assert out.status == "chat" and out.conversation_id is None
    assert "Décrivez votre problème" in out.answer
    embed.assert_not_called()
    search.assert_not_called()


def test_follow_up_is_rewritten_and_uses_history(db):
    first = _turn(db, "Teams ne se lance pas sur Ubuntu", "1. Réinstallez Teams")
    first.web_sources = "http://deja-lu"
    db.commit()
    web = [{"title": "T", "snippet": "S", "url": "http://x"},
           {"title": "D", "snippet": "S", "url": "http://deja-lu"}]
    with patch("chatbot.services.llm.rewrite_question",
               return_value="Teams ne se lance toujours pas sur Ubuntu après réinstallation") as rw, \
         patch("chatbot.services.embeddings.embed", side_effect=RuntimeError("down")), \
         patch("chatbot.services.web_search.search", return_value=web) as search, \
         patch("chatbot.services.web_pages._fetch_text", return_value=""), \
         patch("chatbot.services.reranker.rerank", side_effect=RuntimeError("down")), \
         patch("chatbot.services.llm.generate", return_value="Autre piste") as gen:
        out = pipeline.ask(db, "ça ne marche toujours pas", glpi_user_id=1, parent_id=first.id)
    history = [("Teams ne se lance pas sur Ubuntu", "1. Réinstallez Teams")]
    assert rw.call_args.args == (history, "ça ne marche toujours pas")
    assert search.call_args.args[0].startswith("Teams ne se lance toujours pas")
    assert gen.call_args.args[2] == history
    assert out.web_sources == ["http://x"]  # page déjà utilisée écartée
    conv = db.get(Conversation, out.conversation_id)
    assert conv.parent_id == first.id and conv.question == "ça ne marche toujours pas"
    assert conv.search_question.startswith("Teams ne se lance toujours pas")


def test_follow_up_does_not_serve_same_kb_entry_again(db, vec):
    qa = Qa(question="VPN", answer="Relancez le VPN", source="manual", embedding=vec)
    db.add(qa)
    db.commit()
    first = _turn(db, "Mon VPN ne marche pas", qa.answer, qa=qa)
    with patch("chatbot.services.llm.rewrite_question", return_value="VPN toujours en panne"), \
         patch("chatbot.services.embeddings.embed", return_value=vec), \
         patch("chatbot.services.kb.search", return_value=[(qa, 0.97)]), \
         patch("chatbot.services.web_search.search", return_value=[]), \
         patch("chatbot.services.llm.generate", return_value="Autre piste"):
        out = pipeline.ask(db, "toujours pas", glpi_user_id=1, parent_id=first.id)
    assert out.source == "web+llm"


def test_follow_up_of_someone_else_is_refused(db):
    other = _turn(db, "Q", "A", user=2)
    with pytest.raises(HTTPException) as e:
        pipeline.ask(db, "et ensuite ?", glpi_user_id=1, parent_id=other.id)
    assert e.value.status_code == 404


def test_rewrite_failure_falls_back_to_previous_question(db):
    first = _turn(db, "Imprimante hors ligne", "A")
    with patch("chatbot.services.llm.rewrite_question", side_effect=RuntimeError("down")):
        assert pipeline._standalone([], "toujours pas", first) == "Imprimante hors ligne toujours pas"


def test_previous_turns_oldest_first_and_limited(db):
    a = _turn(db, "1", "a")
    b = _turn(db, "2", "b", parent=a)
    c = _turn(db, "3", "c", parent=b)
    assert [t.question for t in pipeline.previous_turns(db, c, 10)] == ["1", "2", "3"]
    assert [t.question for t in pipeline.previous_turns(db, c, 2)] == ["2", "3"]
    assert pipeline.previous_turns(db, None, 3) == []
