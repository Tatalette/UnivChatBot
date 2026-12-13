"""Seul le plugin GLPI doit appeler l'API : il vérifie la session de
l'utilisateur et transmet son id GLPI. Sans contrôle, n'importe quel poste
du réseau pourrait poser des questions ou ouvrir des tickets au nom de
n'importe qui, valider des réponses ou supprimer des fiches.
Le plugin envoie donc une clé partagée (CHATBOT_API_KEY) dans l'en-tête
X-Chatbot-Key."""
import hmac

from fastapi import Header, HTTPException

from chatbot.config import settings

WEAK_KEYS = {"", "changeme"}


def require_api_key(x_chatbot_key: str | None = Header(None)) -> None:
    expected = settings.chatbot_api_key
    if not x_chatbot_key or not hmac.compare_digest(x_chatbot_key, expected):
        raise HTTPException(401, "Clé d'API absente ou invalide")
