"""Gestion de la base de connaissances par les techniciens : consulter,
corriger, supprimer des fiches. Droits vérifiés côté plugin GLPI."""
import logging
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from chatbot.db.session import get_db
from chatbot.models.db import Qa
from chatbot.models.schemas import ActionOut, KbImportOut, KbItem, KbPage, KbUpdateIn
from chatbot.services import glpi_kb
from chatbot.services.embeddings import embed

router = APIRouter(prefix="/kb")
log = logging.getLogger(__name__)


def _item(qa: Qa) -> KbItem:
    return KbItem(
        qa_id=qa.id,
        question=qa.question,
        answer=qa.answer,
        source=qa.source,
        validated_count=qa.validated_count or 0,
        reviewed_by=qa.reviewed_by,
        created_at=qa.created_at,
        updated_at=qa.updated_at,
        glpi_kb_id=qa.glpi_kb_id,
    )


@router.get("", response_model=KbPage)
def list_kb(
    q: str = "",
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
) -> KbPage:
    stmt = select(Qa)
    if q.strip():
        pattern = f"%{q.strip()}%"
        stmt = stmt.where(or_(Qa.question.ilike(pattern), Qa.answer.ilike(pattern)))
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = db.scalars(
        stmt.order_by(func.coalesce(Qa.updated_at, Qa.created_at).desc(), Qa.id.desc())
        .limit(limit).offset(offset)
    ).all()
    return KbPage(total=total, items=[_item(r) for r in rows])


@router.post("/import-glpi", response_model=KbImportOut)
def import_glpi(db: Session = Depends(get_db)) -> KbImportOut:
    """Synchronise les fiches avec la FAQ de la base de connaissances GLPI."""
    try:
        r = glpi_kb.sync(db)
    except Exception as e:
        db.rollback()
        log.error("Import de la base GLPI impossible : %s", e)
        raise HTTPException(502, f"Import impossible (GLPI ou embeddings injoignable) : {e}")
    return KbImportOut(
        created=r.created, updated=r.updated, unchanged=r.unchanged,
        deleted=r.deleted, ignored=r.ignored, message=r.message,
    )


@router.put("/{qa_id}", response_model=KbItem)
def update_kb(qa_id: int, payload: KbUpdateIn, db: Session = Depends(get_db)) -> KbItem:
    qa = db.get(Qa, qa_id, with_for_update=True)
    if qa is None:
        raise HTTPException(404, "Fiche introuvable")

    new_question = (payload.question or "").strip()
    if new_question and new_question != qa.question:
        # La recherche se fait sur la question : il faut la ré-encoder
        try:
            qa.embedding = embed(new_question)
        except Exception as e:
            db.rollback()
            raise HTTPException(503, f"Service d'embeddings indisponible : {e}")
        qa.question = new_question
    if payload.answer and payload.answer.strip():
        qa.answer = payload.answer.strip()

    qa.reviewed_by = payload.editor_id
    qa.updated_at = datetime.now()
    db.commit()
    db.refresh(qa)
    return _item(qa)


@router.delete("/{qa_id}", response_model=ActionOut)
def delete_kb(qa_id: int, db: Session = Depends(get_db)) -> ActionOut:
    qa = db.get(Qa, qa_id)
    if qa is None:
        raise HTTPException(404, "Fiche introuvable")
    db.delete(qa)  # conversation.qa_id passe à NULL (ON DELETE SET NULL)
    db.commit()
    return ActionOut(ok=True, message=f"Fiche #{qa_id} supprimée")
