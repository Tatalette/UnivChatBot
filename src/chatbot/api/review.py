"""File de relecture des techniciens.

Y arrivent :
- les nouvelles réponses web+llm, acceptées ou refusées par l'utilisateur ;
- les solutions saisies par un technicien dans un ticket ouvert par le chatbot.

Seules les réponses validées ici entrent dans la base de connaissances.
Les droits (techniciens uniquement) sont vérifiés côté plugin GLPI, qui
transmet l'id GLPI du technicien dans `reviewer_id`.
"""
from collections import defaultdict
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from chatbot.config import settings
from chatbot.db.session import get_db
from chatbot.models.db import Conversation, Qa
from chatbot.models.schemas import (
    ActionOut,
    KbMatch,
    ReviewApproveIn,
    ReviewDiscardIn,
    ReviewItem,
    SimilarItem,
)
from chatbot.services import kb

router = APIRouter(prefix="/review")

_SIMILAR_SQL = text("""
    SELECT a.id AS conv_id, b.id AS other_id,
           COALESCE(b.standalone_question, b.question) AS question,
           1 - (a.question_embedding <=> b.question_embedding) AS score
    FROM conversation a
    JOIN conversation b ON a.id <> b.id
    WHERE a.review_status = 'pending' AND b.review_status = 'pending'
      AND a.question_embedding IS NOT NULL AND b.question_embedding IS NOT NULL
      AND 1 - (a.question_embedding <=> b.question_embedding) >= :threshold
    ORDER BY score DESC
""")

_CLOSEST_KB_SQL = text("""
    SELECT c.id AS conv_id, k.id AS qa_id, k.question, k.answer,
           1 - (k.embedding <=> c.question_embedding) AS score
    FROM conversation c
    CROSS JOIN LATERAL (
        SELECT id, question, answer, embedding FROM qa
        ORDER BY embedding <=> c.question_embedding
        LIMIT 1
    ) k
    WHERE c.review_status = 'pending' AND c.question_embedding IS NOT NULL
""")


def _pending(db: Session, conversation_id: int) -> Conversation:
    conv = db.get(Conversation, conversation_id, with_for_update=True)
    if not conv:
        raise HTTPException(404, "Conversation introuvable")
    if conv.review_status != "pending":
        raise HTTPException(409, "Cette réponse a déjà été traitée")
    return conv


def _close_others(
    db: Session, ids: list[int], main: Conversation, status: str, reviewer_id: int
) -> int:
    """Marque d'autres conversations en attente comme traitées avec `main`."""
    closed = 0
    for other_id in set(ids) - {main.id}:
        other = db.get(Conversation, other_id, with_for_update=True)
        if other is None or other.review_status != "pending":
            continue
        other.review_status = status
        other.merged_into = main.id if status == "merged" else None
        other.reviewed_by = reviewer_id
        other.reviewed_at = datetime.now()
        closed += 1
    return closed


@router.get("/count")
def count_pending(db: Session = Depends(get_db)) -> dict:
    n = db.scalar(
        select(func.count()).select_from(Conversation)
        .where(Conversation.review_status == "pending")
    )
    return {"pending": n}


@router.get("", response_model=list[ReviewItem])
def list_pending(db: Session = Depends(get_db)) -> list[ReviewItem]:
    rows = db.scalars(
        select(Conversation)
        .where(Conversation.review_status == "pending")
        # les solutions de techniciens d'abord : ce sont les plus fiables
        .order_by(Conversation.technician_solution.is_(None), Conversation.created_at)
    ).all()

    similar: dict[int, list[SimilarItem]] = defaultdict(list)
    for r in db.execute(_SIMILAR_SQL, {"threshold": settings.review_similar_threshold}):
        similar[r.conv_id].append(
            SimilarItem(conversation_id=r.other_id, question=r.question, score=round(r.score, 3))
        )

    closest: dict[int, KbMatch] = {}
    for r in db.execute(_CLOSEST_KB_SQL):
        if r.score >= settings.review_kb_threshold:
            closest[r.conv_id] = KbMatch(
                qa_id=r.qa_id, question=r.question, answer=r.answer, score=round(r.score, 3)
            )

    items = []
    for c in rows:
        served = db.get(Qa, c.qa_id) if c.qa_id else None
        items.append(ReviewItem(
            conversation_id=c.id,
            glpi_user_id=c.glpi_user_id,
            question=c.search_question,
            user_message=c.question if c.standalone_question else None,
            answer_proposed=c.answer_proposed or "",
            source=c.source or "web+llm",
            user_status=c.status,
            glpi_ticket_id=c.glpi_ticket_id,
            technician_solution=c.technician_solution,
            solved_by=c.solved_by,
            web_sources=c.web_sources.split("\n") if c.web_sources else [],
            created_at=c.created_at,
            similar=similar.get(c.id, []),
            served_qa=KbMatch(qa_id=served.id, question=served.question, answer=served.answer)
            if served else None,
            closest_kb=closest.get(c.id),
        ))
    return items


@router.post("/{conversation_id}/approve", response_model=ActionOut)
def approve(
    conversation_id: int, payload: ReviewApproveIn, db: Session = Depends(get_db)
) -> ActionOut:
    """Le technicien valide (éventuellement après correction) : la Q/R est
    ajoutée à la base de connaissances, ou remplace la réponse d'une fiche."""
    conv = _pending(db, conversation_id)
    default_answer = conv.technician_solution or conv.answer_proposed or ""
    question = (payload.question or conv.search_question).strip()
    answer = (payload.answer or default_answer).strip()
    if not answer:
        raise HTTPException(422, "La réponse ne peut pas être vide")

    if payload.replace_qa_id is not None:
        qa = db.get(Qa, payload.replace_qa_id, with_for_update=True)
        if qa is None:
            raise HTTPException(404, "Fiche de la base introuvable")
        qa.answer = answer
        qa.reviewed_by = payload.reviewer_id
        qa.updated_at = datetime.now()
        message = f"Fiche #{qa.id} mise à jour"
    else:
        try:
            qa = kb.insert(
                db,
                question=question,
                answer=answer,
                source="ticket" if conv.technician_solution else "web+llm",
                reviewed_by=payload.reviewer_id,
            )
        except Exception as e:
            db.rollback()
            raise HTTPException(503, f"Service d'embeddings indisponible : {e}")
        message = f"Fiche #{qa.id} ajoutée à la base de connaissances"

    conv.review_status = "approved"
    conv.reviewed_by = payload.reviewer_id
    conv.reviewed_at = datetime.now()
    closed = _close_others(db, payload.also_close, conv, "merged", payload.reviewer_id)
    db.commit()
    if closed:
        message += f" ({closed} question(s) similaire(s) traitée(s) avec)"
    return ActionOut(ok=True, message=message)


@router.post("/{conversation_id}/discard", response_model=ActionOut)
def discard(
    conversation_id: int, payload: ReviewDiscardIn, db: Session = Depends(get_db)
) -> ActionOut:
    conv = _pending(db, conversation_id)
    conv.review_status = "discarded"
    conv.reviewed_by = payload.reviewer_id
    conv.reviewed_at = datetime.now()
    closed = _close_others(db, payload.also_close, conv, "discarded", payload.reviewer_id)
    db.commit()
    message = "Réponse écartée"
    if closed:
        message += f" ({closed} question(s) similaire(s) aussi)"
    return ActionOut(ok=True, message=message)
