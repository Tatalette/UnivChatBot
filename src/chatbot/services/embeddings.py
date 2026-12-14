import httpx

from chatbot.config import http_timeout, settings


def embed_many(texts: list[str]) -> list[list[float]]:
    """Embeddings d'une liste de textes en un seul appel (API compatible
    OpenAI : Ollama, vLLM, TEI…)."""
    payload = {"model": settings.embeddings_model, "input": texts}
    with httpx.Client(timeout=http_timeout()) as client:
        r = client.post(settings.embeddings_url, json=payload)
        r.raise_for_status()
        data = r.json()["data"]

    vectors = [d["embedding"] for d in sorted(data, key=lambda d: d.get("index", 0))]
    for v in vectors:
        if len(v) != settings.embeddings_dim:
            raise ValueError(
                f"Dimension embedding inattendue : {len(v)} "
                f"(attendu {settings.embeddings_dim}). Ajuste EMBEDDINGS_DIM dans ia.env."
            )
    return vectors


def embed(text: str) -> list[float]:
    return embed_many([text])[0]
