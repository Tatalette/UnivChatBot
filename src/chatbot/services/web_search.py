import logging
import re

from ddgs import DDGS

from chatbot.config import settings

log = logging.getLogger(__name__)

# Les moteurs échouent ponctuellement, et les phrases longues en langage parlé
# échouent plus souvent. Chaque essai change de moteur (web_search_backends) ;
# 1er essai : question telle quelle ; suivants : version simplifiée.
ATTEMPTS = 3

# Mots vides retirés de la version simplifiée (les négations sont gardées :
# « ne marche pas » n'a pas le même sens que « marche »)
_STOPWORDS = {
    "le", "la", "les", "l", "un", "une", "des", "de", "du", "d", "au", "aux",
    "mon", "ma", "mes", "ton", "ta", "tes", "son", "sa", "ses", "notre", "nos",
    "votre", "vos", "leur", "leurs", "je", "j", "tu", "il", "elle", "on", "nous",
    "vous", "ils", "elles", "me", "m", "se", "s", "y", "en", "et", "ou", "à",
    "a", "sur", "dans", "par", "pour", "avec", "est", "c", "ça", "cela", "ce",
    "cet", "cette", "qui", "que", "qu", "quoi", "comment", "bonjour", "merci",
    "svp", "stp",
}


def _clean(raw: list[dict]) -> list[dict]:
    """Garde les résultats exploitables (certains moteurs renvoient des liens
    de redirection relatifs, ex. /go/v1/…)."""
    return [
        {
            "title": r.get("title", ""),
            "snippet": r.get("body", ""),
            "url": r.get("href", "").strip(),
        }
        for r in raw
        if r.get("href", "").strip().startswith(("http://", "https://")) and r.get("body")
    ]


def simplify(query: str) -> str:
    """« Mon wifi eduroam ne marche pas sur mon téléphone ! »
    -> « wifi eduroam ne marche pas téléphone »"""
    words = re.findall(r"[\w-]+", query.lower())
    kept = [w for w in words if w not in _STOPWORDS]
    return " ".join(kept) or query


def search(query: str, n: int | None = None) -> list[dict]:
    """Recherche web via `ddgs`. Optionnelle : en cas d'échec (rate limit,
    pas d'accès Internet), on renvoie une liste vide."""
    n = n or settings.web_top_n
    simple = simplify(query)
    backends = settings.web_search_backend_list
    for attempt in range(1, ATTEMPTS + 1):
        q = query if attempt == 1 else simple
        backend = backends[(attempt - 1) % len(backends)]
        try:
            results = _clean(
                DDGS().text(q, region="fr-fr", max_results=n, backend=backend) or []
            )
        except Exception as e:
            log.warning("Recherche web (essai %d/%d, %s) : %s", attempt, ATTEMPTS, backend, e)
            continue
        if results:
            return results
        log.warning("Recherche web (essai %d/%d, %s) : aucun résultat exploitable",
                    attempt, ATTEMPTS, backend)
    return []
