from fastapi import HTTPException
from sqlalchemy.orm import Session

from chatbot.models.db import Conversation


def get_user_conversation(
    db: Session, conversation_id: int, glpi_user_id: int
) -> Conversation:
    """Conversation en attente d'avis, appartenant à l'utilisateur appelant."""
    conv = db.get(Conversation, conversation_id, with_for_update=True)
    if not conv or conv.glpi_user_id != glpi_user_id:
        raise HTTPException(404, "Conversation introuvable")
    if conv.status != "proposed":
        raise HTTPException(409, "Vous avez déjà donné votre avis sur cette réponse")
    return conv
