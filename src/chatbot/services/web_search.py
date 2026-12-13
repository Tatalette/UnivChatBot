import logging
import re
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait

from ddgs import DDGS

from chatbot.config import settings

log = logging.getLogger(__name__)

# Chaque moteur échoue souvent, au hasard (blocage des requêtes en rafale) :
# sur l'évaluation, un moteur à la fois laissait 5 questions sur 15 sans
# source. On interroge donc tous les moteurs (web_search_backends) en
# parallèle et on garde le premier résultat non vide ; si tous échouent,
# seconde tournée avec la version simplifiée de la question.
ROUNDS = 2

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


def _query(q: str, n: int, backend: str) -> list[dict]:
    return _clean(DDGS().text(q, region="fr-fr", max_results=n, backend=backend) or [])


def _first_results(q: str, n: int, backends: list[str]) -> tuple[list[dict], str | None]:
    """Premier résultat non vide parmi les moteurs interrogés en parallèle."""
    pool = ThreadPoolExecutor(max_workers=len(backends))
    pending = {pool.submit(_query, q, n, b): b for b in backends}
    try:
        while pending:
            done, _ = wait(pending, timeout=settings.web_search_timeout,
                           return_when=FIRST_COMPLETED)
            if not done:
                log.warning("Recherche web : délai dépassé (%s)", ", ".join(pending.values()))
                break
            for future in done:
                backend = pending.pop(future)
                try:
                    results = future.result()
                except Exception as e:
                    log.info("Recherche web (%s) : %s", backend, e)
                    continue
                if results:
                    return results, backend
    finally:
        # Les moteurs encore en cours finissent en arrière-plan, sans nous retenir
        pool.shutdown(wait=False, cancel_futures=True)
    return [], None


def search(query: str, n: int | None = None) -> list[dict]:
    """Recherche web via `ddgs`. Optionnelle : en cas d'échec (rate limit,
    pas d'accès Internet), on renvoie une liste vide."""
    n = n or settings.web_top_n
    backends = settings.web_search_backend_list
    for attempt, q in enumerate((query, simplify(query))[:ROUNDS], 1):
        results, backend = _first_results(q, n, backends)
        if results:
            log.info("Recherche web : %d résultats (%s, tournée %d)", len(results), backend, attempt)
            return results
        log.warning("Recherche web (tournée %d/%d) : aucun moteur n'a répondu", attempt, ROUNDS)
    return []
