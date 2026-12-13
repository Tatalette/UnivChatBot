import httpx
from fastapi import APIRouter
from sqlalchemy import text

from chatbot.config import settings
from chatbot.db.session import SessionLocal

router = APIRouter()


def _http_check(url: str) -> str:
    """Toute réponse HTTP (même 404/405) prouve que le service répond.
    Un simple test TCP ne suffit pas : hors VPN, l'IP publique accepte la
    connexion mais ne répond jamais."""
    try:
        with httpx.Client(timeout=httpx.Timeout(5.0)) as client:
            client.get(url)
        return "ok"
    except httpx.TimeoutException:
        return "timeout (VPN connecté ?)"
    except Exception as e:
        return f"unreachable: {type(e).__name__}"


@router.get("/health")
def health() -> dict:
    checks: dict[str, str] = {}

    try:
        with SessionLocal() as db:
            db.execute(text("SELECT 1"))
        checks["db"] = "ok"
    except Exception as e:
        checks["db"] = f"fail: {e}"

    for name, url in [
        ("embeddings", settings.embeddings_url),
        ("llm", settings.llm_url),
        ("rerank", settings.rerank_url),
        ("glpi", settings.glpi_url.rstrip("/") + "/apirest.php/"),
    ]:
        if name == "rerank" and not url:
            checks[name] = "via embeddings"
            continue
        checks[name] = _http_check(url)

    checks.update(_ollama_models())
    return checks


def _ollama_models() -> dict:
    """Si le LLM est servi par Ollama, vérifie que les modèles sont téléchargés."""
    if "/v1/" not in settings.llm_url or ":11434" not in settings.llm_url:
        return {}
    base = settings.llm_url.split("/v1/")[0]
    try:
        with httpx.Client(timeout=httpx.Timeout(5.0)) as client:
            tags = client.get(f"{base}/api/tags").json()
    except Exception:
        return {"ollama_models": "ollama injoignable"}
    installed = {m["name"] for m in tags.get("models", [])}
    installed |= {n.removesuffix(":latest") for n in installed}
    missing = [
        m for m in (settings.llm_model, settings.embeddings_model) if m not in installed
    ]
    return {
        "ollama_models": "ok" if not missing
        else "en attente : " + ", ".join(missing) + " (téléchargement en cours ?)"
    }
