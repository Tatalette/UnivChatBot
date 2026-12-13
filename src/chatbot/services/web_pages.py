"""Lecture des pages web trouvées par la recherche : au lieu de donner au LLM
les seuls extraits du moteur (2-3 lignes, souvent vagues), on télécharge les
pages, on en extrait le texte principal, on le découpe en passages et on garde
ceux qui répondent le mieux à la question."""
import ipaddress
import logging
import re
import socket
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from urllib.parse import urlparse

import httpx
import trafilatura

from chatbot.config import settings
from chatbot.services import reranker
from chatbot.services.web_search import simplify

log = logging.getLogger(__name__)

USER_AGENT = "Mozilla/5.0 (X11; Linux x86_64) ChatbotSupportUniversite/1.0"
MAX_HTML_BYTES = 2_000_000
CHUNK_CHARS = 900
MAX_CHUNKS_PER_PAGE = 12


@dataclass
class Passage:
    text: str
    url: str
    title: str
    score: float = 0.0


def domain(url: str) -> str:
    host = (urlparse(url).hostname or "").lower()
    return host.removeprefix("www.")


def _matches(host: str, domains: list[str]) -> bool:
    return any(host == d or host.endswith("." + d) for d in domains)


def is_blocked(url: str) -> bool:
    return _matches(domain(url), settings.web_blocked_domain_list)


def is_trusted(url: str) -> bool:
    return _matches(domain(url), settings.web_trusted_domain_list)


class UnsafeURL(Exception):
    pass


def check_public_url(url: str) -> None:
    """Refuse les adresses internes (SSRF) : un résultat de recherche ou une
    redirection vers http://glpi, localhost, 192.168.x.x… ferait lire au
    chatbot des pages du réseau interne et les recopier dans une réponse."""
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise UnsafeURL(url)
    try:
        infos = socket.getaddrinfo(parsed.hostname, parsed.port or 443, proto=socket.IPPROTO_TCP)
    except socket.gaierror as e:
        raise UnsafeURL(f"{url} : {e}") from e
    for info in infos:
        ip = ipaddress.ip_address(info[4][0].split("%")[0])
        if not ip.is_global or ip.is_multicast:
            raise UnsafeURL(f"{url} -> {ip}")


def _check_request(request: httpx.Request) -> None:
    # Appelé pour chaque requête, redirections comprises
    check_public_url(str(request.url))


def _fetch_text(url: str) -> str:
    """Texte principal d'une page, ou "" (page JavaScript, PDF, adresse
    interne, erreur…)."""
    try:
        with httpx.Client(
            timeout=httpx.Timeout(settings.web_fetch_timeout, connect=4.0),
            follow_redirects=True,
            max_redirects=5,
            event_hooks={"request": [_check_request]},
            headers={"User-Agent": USER_AGENT, "Accept-Language": "fr-FR,fr;q=0.9"},
        ) as client, client.stream("GET", url) as r:
            if r.status_code != 200 or "html" not in r.headers.get("content-type", ""):
                return ""
            # Lecture arrêtée à MAX_HTML_BYTES : une page énorme n'est pas
            # téléchargée en entier
            body = b""
            for part in r.iter_bytes():
                body += part
                if len(body) >= MAX_HTML_BYTES:
                    break
            html = body[:MAX_HTML_BYTES].decode(r.encoding or "utf-8", errors="replace")
        return trafilatura.extract(html, include_comments=False, include_tables=True) or ""
    except Exception as e:
        log.info("Page illisible %s : %s", url, type(e).__name__)
        return ""


def chunk(text: str, size: int = CHUNK_CHARS) -> list[str]:
    """Découpe en passages d'environ `size` caractères, sans couper les paragraphes
    (sauf ceux qui dépassent seuls la taille)."""
    chunks: list[str] = []
    current = ""
    for para in (p.strip() for p in text.split("\n")):
        if not para:
            continue
        while len(para) > size:  # paragraphe géant : coupe sur un espace
            cut = para.rfind(" ", 0, size)
            cut = cut if cut > size // 2 else size
            if current:
                chunks.append(current)
                current = ""
            chunks.append(para[:cut].strip())
            para = para[cut:].strip()
        if len(current) + len(para) + 1 > size and current:
            chunks.append(current)
            current = para
        else:
            current = f"{current}\n{para}" if current else para
    if current:
        chunks.append(current)
    return chunks


def collect_passages(results: list[dict]) -> list[Passage]:
    """Télécharge les pages en parallèle ; une page illisible est remplacée
    par l'extrait du moteur de recherche."""
    results = [r for r in results if not is_blocked(r["url"])]
    if settings.web_fetch_pages:
        with ThreadPoolExecutor(max_workers=max(1, len(results))) as pool:
            texts = list(pool.map(_fetch_text, [r["url"] for r in results]))
    else:
        texts = [""] * len(results)

    passages: list[Passage] = []
    for r, text in zip(results, texts):
        parts = chunk(text)[:MAX_CHUNKS_PER_PAGE] if len(text) > 200 else []
        if not parts:
            parts = [r["snippet"]]
        passages.extend(Passage(text=p, url=r["url"], title=r["title"]) for p in parts)
    return passages


def _stems(text: str) -> set[str]:
    # Racine grossière (5 lettres) : « connecter », « connexion » -> « conne »
    return {w[:5] for w in re.findall(r"\w+", text.lower()) if len(w) > 2}


def prefilter(question: str, passages: list[Passage], limit: int) -> list[Passage]:
    """Garde les `limit` passages qui contiennent le plus de mots de la question
    (à égalité : ordre du moteur). Évite d'envoyer 40 passages à l'embedding."""
    if len(passages) <= limit:
        return passages
    keys = _stems(simplify(question))
    order = sorted(
        range(len(passages)),
        key=lambda i: (-len(keys & _stems(passages[i].text)), i),
    )
    return [passages[i] for i in sorted(order[:limit])]


def best_passages(question: str, passages: list[Passage], top_k: int) -> list[Passage]:
    """Classe les passages (reranker ou similarité d'embeddings) avec un bonus
    pour les sites de confiance. En cas d'échec : ordre du moteur, 1 par page."""
    if not passages:
        return []
    passages = prefilter(question, passages, settings.web_max_ranked_passages)
    try:
        scored = reranker.rerank(question, [p.text for p in passages])
        for idx, score in scored:
            if 0 <= idx < len(passages):
                passages[idx].score = score + (
                    settings.web_trusted_boost if is_trusted(passages[idx].url) else 0.0
                )
        ranked = sorted(passages, key=lambda p: p.score, reverse=True)
    except Exception as e:
        log.warning("Classement des passages impossible (%s), ordre du moteur", e)
        seen, ranked = set(), []
        for p in passages:
            if p.url not in seen:
                seen.add(p.url)
                ranked.append(p)
    return ranked[:top_k]
