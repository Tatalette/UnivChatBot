from unittest.mock import patch

from chatbot.services import web_pages
from chatbot.services.web_pages import Passage


def test_chunk_respects_size_and_paragraphs():
    text = "\n".join(["a" * 300, "b" * 300, "c" * 300, "", "d" * 2000])
    parts = web_pages.chunk(text, size=700)
    assert all(len(p) <= 700 for p in parts)
    assert parts[0] == "a" * 300 + "\n" + "b" * 300
    assert "".join(parts).replace("\n", "").count("d") == 2000


def test_domains():
    with patch.object(web_pages.settings, "web_trusted_domains", "microsoft.com,univ-corse.fr"), \
         patch.object(web_pages.settings, "web_blocked_domains", "youtube.com"):
        assert web_pages.is_trusted("https://support.microsoft.com/fr-fr/x")
        assert web_pages.is_trusted("https://www.univ-corse.fr/")
        assert not web_pages.is_trusted("https://notmicrosoft.com/")
        assert web_pages.is_blocked("https://m.youtube.com/watch?v=1")


def test_collect_uses_page_text_or_snippet_and_skips_blocked():
    results = [
        {"title": "A", "snippet": "extrait A", "url": "https://a.example/"},
        {"title": "B", "snippet": "extrait B", "url": "https://b.example/"},
        {"title": "V", "snippet": "vidéo", "url": "https://www.youtube.com/watch"},
    ]
    pages = {"https://a.example/": "Texte complet de la page A. " * 20, "https://b.example/": ""}
    with patch.object(web_pages, "_fetch_text", side_effect=lambda u: pages[u]):
        passages = web_pages.collect_passages(results)
    assert {p.url for p in passages} == {"https://a.example/", "https://b.example/"}
    assert any("Texte complet" in p.text for p in passages)
    assert [p.text for p in passages if p.url == "https://b.example/"] == ["extrait B"]


def test_best_passages_trusted_boost():
    passages = [Passage("x", "https://blog.example/", "t"), Passage("y", "https://support.microsoft.com/", "t")]
    with patch.object(web_pages.settings, "web_trusted_domains", "microsoft.com"), \
         patch.object(web_pages.settings, "web_trusted_boost", 0.05), \
         patch("chatbot.services.reranker.rerank", return_value=[(0, 0.80), (1, 0.77)]):
        best = web_pages.best_passages("q", passages, top_k=1)
    assert best[0].url == "https://support.microsoft.com/"


def test_best_passages_fallback_one_per_page():
    passages = [Passage("1", "https://a/", "t"), Passage("2", "https://a/", "t"), Passage("3", "https://b/", "t")]
    with patch("chatbot.services.reranker.rerank", side_effect=RuntimeError):
        best = web_pages.best_passages("q", passages, top_k=4)
    assert [p.text for p in best] == ["1", "3"]


def test_prefilter_keeps_passages_sharing_question_words():
    passages = [
        Passage("Recette de la tarte aux figues", "https://a", "a"),
        Passage("Pour vous connecter à eduroam, installez le certificat", "https://b", "b"),
        Passage("Politique de cookies du site", "https://c", "c"),
        Passage("Connexion eduroam impossible sous Windows : oubliez le réseau", "https://d", "d"),
    ]
    kept = web_pages.prefilter("Je n'arrive pas à me connecter à eduroam sur Windows", passages, 2)
    assert [p.url for p in kept] == ["https://b", "https://d"]  # ordre du moteur conservé
    assert web_pages.prefilter("q", passages, 10) == passages
