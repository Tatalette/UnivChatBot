import logging

from ddgs import DDGS

from chatbot.config import settings

log = logging.getLogger(__name__)


def search(query: str, n: int | None = None) -> list[dict]:
    """Recherche web (DuckDuckGo & co via `ddgs`). Optionnelle : en cas
    d'erreur (rate limit, pas d'accès Internet), on renvoie une liste vide."""
    n = n or settings.web_top_n
    try:
        raw = DDGS().text(query, region="fr-fr", max_results=n) or []
    except Exception as e:
        log.warning("Recherche web impossible : %s", e)
        return []
    return [
        {
            "title": r.get("title", ""),
            "snippet": r.get("body", ""),
            "url": r.get("href", ""),
        }
        for r in raw
    ]
