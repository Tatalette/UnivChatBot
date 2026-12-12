from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field


class AskIn(BaseModel):
    question: str = Field(..., min_length=1, max_length=4000)
    glpi_user_id: int


class AskOut(BaseModel):
    status: Literal["found_in_kb", "proposed"]
    answer: str
    source: Literal["kb", "web+llm"]
    conversation_id: int
    web_sources: list[str] = []


class ActionIn(BaseModel):
    """Avis de l'utilisateur sur une réponse (/validate ou /reject)."""

    conversation_id: int
    glpi_user_id: int


class ActionOut(BaseModel):
    ok: bool
    ticket_id: Optional[int] = None
    message: Optional[str] = None


class ReviewItem(BaseModel):
    conversation_id: int
    glpi_user_id: int
    question: str
    answer_proposed: str
    user_status: Literal["accepted", "rejected"]
    glpi_ticket_id: Optional[int] = None
    web_sources: list[str] = []
    created_at: Optional[datetime] = None


class ReviewApproveIn(BaseModel):
    """Le technicien peut corriger la question et/ou la réponse avant
    de l'enregistrer dans la base de connaissances."""

    reviewer_id: int
    question: Optional[str] = Field(None, min_length=1, max_length=4000)
    answer: Optional[str] = Field(None, min_length=1)


class ReviewDiscardIn(BaseModel):
    reviewer_id: int
