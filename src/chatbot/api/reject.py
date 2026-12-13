import logging

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from chatbot.api._common import get_user_conversation
from chatbot.db.session import get_db
from chatbot.models.db import Conversation
from chatbot.models.schemas import ActionIn, ActionOut
from chatbot.services import glpi, pipeline

# Tours précédents recopiés dans le ticket
TICKET_HISTORY_TURNS = 10

router = APIRouter()
log = logging.getLogger(__name__)


@router.post("/reject", response_model=ActionOut)
def reject(payload: ActionIn, db: Session = Depends(get_db)) -> ActionOut:
    """L'utilisateur refuse la réponse : un ticket GLPI est ouvert à son nom
    pour qu'un technicien le prenne en charge. Une nouvelle réponse (web+llm)
    est aussi placée dans la file de relecture du technicien."""
    conv = get_user_conversation(db, payload.conversation_id, payload.glpi_user_id)

    try:
        parent = db.get(Conversation, conv.parent_id) if conv.parent_id else None
        turns = pipeline.previous_turns(db, parent, TICKET_HISTORY_TURNS)
        ticket_id = glpi.create_ticket(
            question=conv.search_question,
            proposed_answer=conv.answer_proposed or "",
            user_id=conv.glpi_user_id,
            user_message=conv.question if conv.standalone_question else None,
            history=[(t.question, t.answer_proposed or "") for t in turns],
        )
    except Exception as e:
        log.error("Création du ticket GLPI impossible : %s", e)
        db.rollback()
        raise HTTPException(502, "Impossible de créer le ticket GLPI, réessayez.")

    conv.status = "rejected"
    conv.glpi_ticket_id = ticket_id
    if conv.source == "web+llm":
        conv.review_status = "pending"
    db.commit()
    return ActionOut(ok=True, ticket_id=ticket_id, message="Ticket GLPI créé")
