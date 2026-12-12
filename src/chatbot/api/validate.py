from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from chatbot.api._common import get_user_conversation
from chatbot.db.session import get_db
from chatbot.models.db import Qa
from chatbot.models.schemas import ActionIn, ActionOut

router = APIRouter()


@router.post("/validate", response_model=ActionOut)
def validate(payload: ActionIn, db: Session = Depends(get_db)) -> ActionOut:
    """L'utilisateur indique que la réponse résout son problème."""
    conv = get_user_conversation(db, payload.conversation_id, payload.glpi_user_id)
    conv.status = "accepted"

    if conv.source == "kb":
        # Réponse déjà validée par un technicien : on compte juste la satisfaction
        if conv.qa_id and (qa := db.get(Qa, conv.qa_id)):
            qa.validated_count = (qa.validated_count or 0) + 1
        message = "Merci pour votre retour."
    else:
        # Nouvelle réponse : elle n'entre dans la KB qu'après relecture technicien
        conv.review_status = "pending"
        message = "Merci ! Un technicien va vérifier cette réponse avant de l'enregistrer."

    db.commit()
    return ActionOut(ok=True, message=message)
