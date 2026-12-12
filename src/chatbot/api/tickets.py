"""Retour d'information depuis GLPI : quand un technicien résout un ticket
ouvert par le chatbot, sa solution est proposée en relecture pour enrichir
la base de connaissances (le chatbot apprend des techniciens)."""
import logging
import re

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from chatbot.db.session import get_db
from chatbot.models.db import Conversation
from chatbot.models.schemas import ActionOut

router = APIRouter(prefix="/tickets")
log = logging.getLogger(__name__)


class SolutionIn(BaseModel):
    content: str = Field(..., min_length=1)  # texte brut (converti par le plugin)
    solver_id: int


def _clean_solution(text: str) -> str:
    """Nettoie le texte issu du HTML GLPI (puces indentées, lignes vides)."""
    lines = [re.sub(r"^\s*[*-]\s+", "• ", line).rstrip() for line in text.splitlines()]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


@router.post("/{ticket_id}/solution", response_model=ActionOut)
def ticket_solution(
    ticket_id: int, payload: SolutionIn, db: Session = Depends(get_db)
) -> ActionOut:
    conv = db.scalars(
        select(Conversation)
        .where(Conversation.glpi_ticket_id == ticket_id)
        .with_for_update()
    ).first()
    if conv is None:
        # Ticket non créé par le chatbot : rien à faire
        raise HTTPException(404, "Ticket non lié au chatbot")

    conv.technician_solution = _clean_solution(payload.content)
    conv.solved_by = payload.solver_id

    if conv.review_status == "approved":
        # Déjà capitalisé : on garde la solution pour information seulement
        db.commit()
        return ActionOut(ok=True, message="Solution enregistrée (déjà capitalisée)")

    # Nouvelle relecture (même si la réponse IA avait été écartée : la
    # solution du technicien est une information nouvelle)
    conv.review_status = "pending"
    conv.reviewed_by = None
    conv.reviewed_at = None
    conv.merged_into = None
    db.commit()
    log.info("Solution du ticket %s placée en relecture (conversation %s)", ticket_id, conv.id)
    return ActionOut(ok=True, message="Solution placée en relecture")
