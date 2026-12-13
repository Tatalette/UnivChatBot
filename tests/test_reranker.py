from chatbot.services.reranker import _parse


def test_parse_formats():
    assert _parse([0.1, 0.9]) == [(0, 0.1), (1, 0.9)]
    assert _parse({"scores": [0.5]}) == [(0, 0.5)]
    assert _parse([{"index": 1, "relevance_score": 0.7}]) == [(1, 0.7)]
    assert _parse({"results": [[2, 0.3]]}) == [(2, 0.3)]


def test_rerank_without_server_uses_embeddings(monkeypatch):
    from chatbot.services import reranker

    monkeypatch.setattr(reranker.settings, "rerank_url", "")
    vecs = {"q": [1.0, 0.0], "proche": [0.9, 0.1], "loin": [0.0, 1.0]}
    monkeypatch.setattr(reranker, "embed_many", lambda texts: [vecs[t] for t in texts])
    ranked = reranker.rerank("q", ["loin", "proche"], top_k=1)
    assert ranked[0][0] == 1  # "proche"
