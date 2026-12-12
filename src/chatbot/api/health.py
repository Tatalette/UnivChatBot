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
        checks[name] = _http_check(url)

    return checks
