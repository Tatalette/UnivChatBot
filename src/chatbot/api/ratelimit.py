"""Limite le nombre de questions par utilisateur : le LLM local traite une
question à la fois, un utilisateur qui enchaîne les envois (ou un script)
bloquerait tous les autres. Compteur en mémoire : suffisant avec un seul
processus uvicorn (à remplacer par Redis si l'API passe à plusieurs)."""
import threading
import time
from collections import defaultdict, deque

from fastapi import HTTPException

from chatbot.config import settings


class RateLimiter:
    def __init__(self) -> None:
        self._hits: dict[int, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, user_id: int, limit: int, window: float, now: float | None = None) -> None:
        """Lève 429 si `user_id` a déjà fait `limit` appels dans la fenêtre."""
        if limit <= 0:
            return
        now = time.monotonic() if now is None else now
        with self._lock:
            hits = self._hits[user_id]
            while hits and hits[0] <= now - window:
                hits.popleft()
            if len(hits) >= limit:
                wait = int(hits[0] + window - now) + 1
                raise HTTPException(
                    429, f"Trop de questions en peu de temps : réessayez dans {wait} s."
                )
            hits.append(now)


ask_limiter = RateLimiter()


def check_ask(user_id: int) -> None:
    ask_limiter.check(user_id, settings.ask_rate_limit, settings.ask_rate_window)
