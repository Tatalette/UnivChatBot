from unittest.mock import patch

from chatbot.services import web_search


def test_search_retries_and_filters_relative_links():
    good = [
        {"title": "T", "body": "B", "href": "/go/v1/xyz"},
        {"title": "T2", "body": "B2", "href": "https://ok.example"},
    ]
    with patch.object(web_search, "DDGS") as ddgs:
        ddgs.return_value.text.side_effect = [Exception("No results found."), good]
        out = web_search.search("q", n=5)
    assert [r["url"] for r in out] == ["https://ok.example"]
    assert ddgs.return_value.text.call_count == 2


def test_search_gives_up_quietly():
    with patch.object(web_search, "DDGS") as ddgs:
        ddgs.return_value.text.side_effect = Exception("down")
        assert web_search.search("q") == []
