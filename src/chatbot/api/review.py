"""File de relecture des nouvelles réponses par les techniciens.

Les droits (seul un technicien peut appeler ces routes) sont vérifiés côté
plugin GLPI, qui transmet l'id GLPI du technicien dans `reviewer_id`.
"""
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from chatbot.db.session import get_db
from chatbot.models.db import Conversation
from chatbot.models.schemas import (
    ActionOut,
    ReviewApproveIn,
    ReviewDiscardIn,
    ReviewItem,
)
from chatbot.services import kb

router = APIRouter(prefix="/review")


def _pending(db: Session, conversation_id: int) -> Conversation:
    conv = db.get(Conversation, conversation_id, with_for_update=True)
    if not conv:
        raise HTTPException(404, "Conversation introuvable")
    if conv.review_status != "pending":
        raise HTTPException(409, "Cette réponse a déjà été traitée")
    return conv


@router.get("", response_model=list[ReviewItem])
def list_pending(db: Session = Depends(get_db)) -> list[ReviewItem]:
    rows = db.scalars(
        select(Conversation)
        .where(Conversation.review_status == "pending")
        .order_by(Conversation.created_at)
    ).all()
    return [
        ReviewItem(
            conversation_id=c.id,
            glpi_user_id=c.glpi_user_id,
            question=c.question,
            answer_proposed=c.answer_proposed or "",
            user_status=c.status,
            glpi_ticket_id=c.glpi_ticket_id,
            web_sources=(c.web_sources or "").split("\n") if c.web_sources else [],
            created_at=c.created_at,
        )
        for c in rows
    ]


@router.post("/{conversation_id}/approve", response_model=ActionOut)
def approve(
    conversation_id: int, payload: ReviewApproveIn, db: Session = Depends(get_db)
) -> ActionOut:
    """Le technicien valide (éventuellement après correction) : la Q/R est
    enregistrée dans la base de connaissances du chatbot."""
    conv = _pending(db, conversation_id)
    question = (payload.question or conv.question).strip()
    answer = (payload.answer or conv.answer_proposed or "").strip()
    if not answer:
        raise HTTPException(422, "La réponse ne peut pas être vide")

    try:
        kb.insert(
            db,
            question=question,
            answer=answer,
            source="web+llm",
            reviewed_by=payload.reviewer_id,
        )
    except Exception as e:
        db.rollback()
        raise HTTPException(503, f"Service d'embeddings indisponible : {e}")

    conv.review_status = "approved"
    conv.reviewed_by = payload.reviewer_id
    conv.reviewed_at = datetime.now()
    db.commit()
    return ActionOut(ok=True, message="Réponse enregistrée dans la base de connaissances")


@router.post("/{conversation_id}/discard", response_model=ActionOut)
def discard(
    conversation_id: int, payload: ReviewDiscardIn, db: Session = Depends(get_db)
) -> ActionOut:
    conv = _pending(db, conversation_id)
    conv.review_status = "discarded"
    conv.reviewed_by = payload.reviewer_id
    conv.reviewed_at = datetime.now()
    db.commit()
    return ActionOut(ok=True, message="Réponse écartée")
