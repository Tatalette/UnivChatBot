from unittest.mock import patch

import httpx
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from chatbot.api.ratelimit import RateLimiter
from chatbot.main import app
from chatbot.services import web_pages


@pytest.fixture
def client():
    # Sans « with » : le démarrage (migrations, contrôle de la clé) n'est pas lancé
    with patch("chatbot.api.security.settings.chatbot_api_key", "cle-de-test-assez-longue"):
        yield TestClient(app)


def test_api_requires_shared_key(client):
    assert client.get("/review/count").status_code == 401
    assert client.get("/review/count", headers={"X-Chatbot-Key": "mauvaise"}).status_code == 401
    for path in ("/ask", "/reject", "/validate", "/kb/import-glpi", "/tickets/1/solution"):
        assert client.post(path, json={}).status_code == 401, path
    assert client.delete("/kb/1").status_code == 401


def test_valid_key_passes(client):
    r = client.post("/ask", json={"question": "Bonjour", "glpi_user_id": 999},
                    headers={"X-Chatbot-Key": "cle-de-test-assez-longue"})
    assert r.status_code == 200 and r.json()["status"] == "chat"


def test_health_stays_public(client):
    with patch("chatbot.api.health._http_check", return_value="ok"), \
         patch("chatbot.api.health._ollama_models", return_value={}):
        assert client.get("/health").status_code != 401


def test_rate_limit_per_user():
    rl = RateLimiter()
    for t in range(3):
        rl.check(1, limit=3, window=60, now=float(t))
    with pytest.raises(HTTPException) as e:
        rl.check(1, limit=3, window=60, now=10.0)
    assert e.value.status_code == 429 and "51 s" in e.value.detail
    rl.check(2, limit=3, window=60, now=10.0)  # un autre utilisateur n'est pas bloqué
    rl.check(1, limit=3, window=60, now=61.0)  # le plus ancien appel est sorti de la fenêtre
    rl.check(1, limit=0, window=60, now=61.0)  # 0 = sans limite


@pytest.mark.parametrize("url", [
    "http://localhost/", "http://127.0.0.1:8000/kb", "http://glpi/front/central.php",
    "http://192.168.1.10/", "http://10.0.0.1/", "http://169.254.169.254/latest/meta-data",
    "http://[::1]/", "file:///etc/passwd", "ftp://example.org/",
])
def test_internal_urls_are_refused(url):
    with pytest.raises(web_pages.UnsafeURL):
        web_pages.check_public_url(url)


def test_public_url_allowed():
    with patch("socket.getaddrinfo", return_value=[(2, 1, 6, "", ("93.184.216.34", 443))]):
        web_pages.check_public_url("https://example.org/page")


def test_redirect_to_internal_address_is_not_read():
    def handler(request):
        if request.url.host == "public.example":
            return httpx.Response(302, headers={"Location": "http://127.0.0.1:8000/kb"})
        return httpx.Response(200, html="<p>secret interne</p>" * 50)

    real_client = httpx.Client

    def client_with_mock(**kw):
        return real_client(transport=httpx.MockTransport(handler), **kw)

    public = [(2, 1, 6, "", ("93.184.216.34", 80))]
    with patch("socket.getaddrinfo", side_effect=lambda host, *a, **k:
               public if host == "public.example" else [(2, 1, 6, "", ("127.0.0.1", 80))]), \
         patch("chatbot.services.web_pages.httpx.Client", side_effect=client_with_mock):
        assert web_pages._fetch_text("http://public.example/") == ""


def test_page_download_is_capped():
    big = b"<html><body>" + b"<p>texte</p>" * 400_000 + b"</body></html>"  # ~4,8 Mo

    real_client = httpx.Client

    def client_with_mock(**kw):
        return real_client(transport=httpx.MockTransport(
            lambda req: httpx.Response(200, content=big, headers={"content-type": "text/html"})), **kw)

    with patch("socket.getaddrinfo", return_value=[(2, 1, 6, "", ("93.184.216.34", 80))]), \
         patch("chatbot.services.web_pages.httpx.Client", side_effect=client_with_mock), \
         patch("chatbot.services.web_pages.trafilatura.extract", return_value="ok") as extract:
        assert web_pages._fetch_text("http://public.example/") == "ok"
    assert len(extract.call_args.args[0]) <= web_pages.MAX_HTML_BYTES
