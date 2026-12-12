from chatbot.services.reranker import _parse


def test_parse_formats():
    assert _parse([0.1, 0.9]) == [(0, 0.1), (1, 0.9)]
    assert _parse({"scores": [0.5]}) == [(0, 0.5)]
    assert _parse([{"index": 1, "relevance_score": 0.7}]) == [(1, 0.7)]
    assert _parse({"results": [[2, 0.3]]}) == [(2, 0.3)]
