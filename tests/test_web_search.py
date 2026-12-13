from unittest.mock import patch

from chatbot.services import web_search

OK = [{"title": "T", "body": "B", "href": "https://ok.example"}]


def _fake_ddgs(behaviour):
    """behaviour(query, backend) -> liste ou exception."""
    class Fake:
        def text(self, q, region, max_results, backend):
            r = behaviour(q, backend)
            if isinstance(r, Exception):
                raise r
            return r
    return Fake


def test_first_engine_with_results_wins_and_relative_links_are_filtered():
    def behaviour(q, backend):
        if backend == "bing":
            return Exception("No results found.")
        if backend == "google":
            return [{"title": "T", "body": "B", "href": "/go/v1/xyz"}] + OK
        return []
    with patch.object(web_search, "DDGS", _fake_ddgs(behaviour)), \
         patch.object(web_search.settings, "web_search_backends", "bing,google,yahoo"):
        out = web_search.search("q", n=5)
    assert [r["url"] for r in out] == ["https://ok.example"]


def test_all_engines_are_queried_in_parallel():
    seen = []

    def behaviour(q, backend):
        seen.append((q, backend))
        return []
    with patch.object(web_search, "DDGS", _fake_ddgs(behaviour)), \
         patch.object(web_search.settings, "web_search_backends", "bing, yahoo"):
        assert web_search.search("Mon VPN ne marche pas", n=5) == []
    # 1re tournée : question telle quelle ; 2e : version simplifiée
    assert sorted(seen) == sorted([
        ("Mon VPN ne marche pas", "bing"), ("Mon VPN ne marche pas", "yahoo"),
        ("vpn ne marche pas", "bing"), ("vpn ne marche pas", "yahoo"),
    ])


def test_simplified_round_used_when_first_fails():
    def behaviour(q, backend):
        return OK if q == "vpn ne marche pas" else Exception("x")
    with patch.object(web_search, "DDGS", _fake_ddgs(behaviour)):
        assert len(web_search.search("Mon VPN ne marche pas", n=5)) == 1


def test_search_gives_up_quietly():
    with patch.object(web_search, "DDGS", _fake_ddgs(lambda q, b: Exception("down"))):
        assert web_search.search("q") == []


def test_simplify_keeps_meaning():
    assert web_search.simplify("Mon wifi eduroam ne marche pas sur mon téléphone !") == \
        "wifi eduroam ne marche pas téléphone"
    assert web_search.simplify("L'imprimante de l'accueil n'imprime plus <rien>") == \
        "imprimante accueil n imprime plus rien"
