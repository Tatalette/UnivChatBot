import logging

from ddgs import DDGS

from chatbot.config import settings

log = logging.getLogger(__name__)

ATTEMPTS = 2  # ddgs alterne entre moteurs : un échec ponctuel est fréquent


def _clean(raw: list[dict]) -> list[dict]:
    """Garde les résultats exploitables (certains moteurs renvoient des liens
    de redirection relatifs, ex. /go/v1/…)."""
    return [
        {
            "title": r.get("title", ""),
            "snippet": r.get("body", ""),
            "url": r.get("href", ""),
        }
        for r in raw
        if r.get("href", "").startswith(("http://", "https://")) and r.get("body")
    ]


def search(query: str, n: int | None = None) -> list[dict]:
    """Recherche web via `ddgs`. Optionnelle : en cas d'échec (rate limit,
    pas d'accès Internet), on renvoie une liste vide."""
    n = n or settings.web_top_n
    for attempt in range(1, ATTEMPTS + 1):
        try:
            results = _clean(DDGS().text(query, region="fr-fr", max_results=n) or [])
        except Exception as e:
            log.warning("Recherche web (essai %d/%d) : %s", attempt, ATTEMPTS, e)
            continue
        if results:
            return results
        log.warning("Recherche web (essai %d/%d) : aucun résultat exploitable", attempt, ATTEMPTS)
    return []
