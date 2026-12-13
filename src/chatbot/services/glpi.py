import html

import httpx

from chatbot.config import http_timeout, settings


class GlpiClient:
    """Client minimal de l'API REST GLPI (apirest.php)."""

    def __init__(self) -> None:
        self.base = settings.glpi_url.rstrip("/")
        self.app_token = settings.glpi_app_token
        self.user_token = settings.glpi_user_token
        self._session_token: str | None = None

    def _headers(self) -> dict:
        h = {"App-Token": self.app_token, "Content-Type": "application/json"}
        if self._session_token:
            h["Session-Token"] = self._session_token
        else:
            h["Authorization"] = f"user_token {self.user_token}"
        return h

    def init_session(self) -> str:
        self._session_token = None
        url = f"{self.base}/apirest.php/initSession"
        with httpx.Client(timeout=http_timeout()) as client:
            r = client.get(url, headers=self._headers())
            r.raise_for_status()
            self._session_token = r.json()["session_token"]
        return self._session_token

    def _post(self, path: str, payload: dict) -> dict:
        """POST avec ré-ouverture de session si elle a expiré (401)."""
        if not self._session_token:
            self.init_session()
        url = f"{self.base}/apirest.php/{path}"
        with httpx.Client(timeout=http_timeout()) as client:
            r = client.post(url, headers=self._headers(), json=payload)
            if r.status_code == 401:
                self.init_session()
                r = client.post(url, headers=self._headers(), json=payload)
            r.raise_for_status()
            return r.json()

    def create_ticket(self, name: str, content: str, requester_id: int) -> int:
        payload = {
            "input": {
                "name": name[:255],
                "content": content,
                "type": 1,  # 1 = incident
                "status": 1,  # 1 = nouveau
                "_users_id_requester": requester_id,
            }
        }
        return int(self._post("Ticket", payload)["id"])


_glpi = GlpiClient()


def _p(text: str) -> str:
    return "<p>" + html.escape(text).replace("\n", "<br>") + "</p>"


def create_ticket(
    question: str,
    proposed_answer: str,
    user_id: int,
    user_message: str | None = None,
    history: list[tuple[str, str]] | None = None,
) -> int:
    """Ticket au nom de l'utilisateur. `question` : question autonome (titre) ;
    `user_message` : message tapé s'il diffère ; `history` : tours précédents
    de la discussion [(message, réponse du chatbot)], du plus ancien au plus récent."""
    content = "<p><strong>Question posée au chatbot :</strong></p>" + _p(question)
    if user_message and user_message != question:
        content += "<p><strong>Message de l'utilisateur :</strong></p>" + _p(user_message)
    if history:
        content += "<p><strong>Échange précédent avec le chatbot :</strong></p>"
        for i, (q, a) in enumerate(history, 1):
            content += (
                f"<p><em>{i}. Utilisateur :</em></p>" + _p(q)
                + "<p><em>Chatbot :</em></p>" + _p(a or "(aucune)")
            )
    content += (
        "<p><strong>Réponse proposée par le chatbot (refusée par l'utilisateur) :</strong></p>"
        + _p(proposed_answer or "(aucune)")
    )
    return _glpi.create_ticket(
        name=f"[Chatbot] {question[:100]}",
        content=content,
        requester_id=user_id,
    )
