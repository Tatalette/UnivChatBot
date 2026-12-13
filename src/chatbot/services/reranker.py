import math

import httpx

from chatbot.config import http_timeout, settings
from chatbot.services.embeddings import embed_many


def _parse(data) -> list[tuple[int, float]]:
    """Normalise les formats de réponse courants des serveurs de rerank :
      - [0.1, 0.9, ...]                              (scores dans l'ordre des paires)
      - {"scores": [...]} / {"results": [...]}
      - [{"index": 0, "score": 0.9}, ...]           (ou relevance_score)
      - [[0, 0.9], ...]
    """
    if isinstance(data, dict):
        for key in ("results", "scores", "data"):
            if key in data:
                data = data[key]
                break

    scored: list[tuple[int, float]] = []
    for pos, item in enumerate(data or []):
        if isinstance(item, (int, float)):
            scored.append((pos, float(item)))
        elif isinstance(item, dict):
            idx = item.get("index", item.get("idx", pos))
            score = item.get(
                "score", item.get("relevance_score", item.get("relevance", 0.0))
            )
            scored.append((int(idx), float(score)))
        elif isinstance(item, (list, tuple)) and len(item) >= 2:
            scored.append((int(item[0]), float(item[1])))
    return scored


def _cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


def _rerank_with_embeddings(question: str, candidates: list[str]) -> list[tuple[int, float]]:
    """Sans serveur de rerank (ex. Ollama) : similarité cosinus entre la
    question et chaque candidat, calculée avec le modèle d'embeddings."""
    qvec, *cvecs = embed_many([question, *candidates])
    return [(i, _cosine(qvec, v)) for i, v in enumerate(cvecs)]


def _rerank_with_server(question: str, candidates: list[str]) -> list[tuple[int, float]]:
    pairs = [[question, c] for c in candidates]
    with httpx.Client(timeout=http_timeout()) as client:
        r = client.post(settings.rerank_url, json={"pairs": pairs})
        r.raise_for_status()
        return _parse(r.json())


def rerank(
    question: str, candidates: list[str], top_k: int | None = None
) -> list[tuple[int, float]]:
    """Retourne [(index_candidat, score), ...] triés par score décroissant.
    Utilise le serveur de rerank si RERANK_URL est défini, sinon les embeddings."""
    if not candidates:
        return []

    if settings.rerank_url:
        scored = _rerank_with_server(question, candidates)
    else:
        scored = _rerank_with_embeddings(question, candidates)

    scored.sort(key=lambda x: x[1], reverse=True)
    if top_k:
        scored = scored[:top_k]
    return scored
