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
    assert ddgs.return_value.text.call_count == 2  # succès au 2e essai


def test_search_gives_up_quietly():
    with patch.object(web_search, "DDGS") as ddgs:
        ddgs.return_value.text.side_effect = Exception("down")
        assert web_search.search("q") == []


def test_simplify_keeps_meaning():
    assert web_search.simplify("Mon wifi eduroam ne marche pas sur mon téléphone !") == \
        "wifi eduroam ne marche pas téléphone"
    assert web_search.simplify("L'imprimante de l'accueil n'imprime plus <rien>") == \
        "imprimante accueil n imprime plus rien"


def test_retries_use_simplified_query():
    with patch.object(web_search, "DDGS") as ddgs:
        ddgs.return_value.text.side_effect = [Exception("x"), [], [
            {"title": "T", "body": "B", "href": "https://ok"}]]
        out = web_search.search("Mon VPN ne marche pas", n=5)
    queries = [c.args[0] for c in ddgs.return_value.text.call_args_list]
    assert queries == ["Mon VPN ne marche pas", "vpn ne marche pas", "vpn ne marche pas"]
    assert len(out) == 1


def test_each_attempt_uses_next_backend():
    with patch.object(web_search.settings, "web_search_backends", "bing, yahoo"), \
         patch.object(web_search, "DDGS") as ddgs:
        ddgs.return_value.text.side_effect = Exception("x")
        web_search.search("q", n=5)
    backends = [c.kwargs["backend"] for c in ddgs.return_value.text.call_args_list]
    assert backends == ["bing", "yahoo", "bing"]
