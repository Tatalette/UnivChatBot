from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field


class AskIn(BaseModel):
    question: str = Field(..., min_length=1, max_length=4000)
    glpi_user_id: int
    # Tour précédent de la même discussion (suite : « ça ne marche toujours pas »)
    parent_id: Optional[int] = None


class AskOut(BaseModel):
    # chat : simple politesse (« Bonjour », « merci »), rien n'est enregistré
    status: Literal["found_in_kb", "proposed", "chat"]
    answer: str
    source: Literal["kb", "web+llm", "chat"]
    conversation_id: Optional[int] = None
    web_sources: list[str] = []


class ActionIn(BaseModel):
    """Avis de l'utilisateur sur une réponse (/validate ou /reject)."""

    conversation_id: int
    glpi_user_id: int


class ActionOut(BaseModel):
    ok: bool
    ticket_id: Optional[int] = None
    message: Optional[str] = None


class SimilarItem(BaseModel):
    conversation_id: int
    question: str
    score: float


class KbMatch(BaseModel):
    qa_id: int
    question: str
    answer: str
    score: Optional[float] = None


class ReviewItem(BaseModel):
    conversation_id: int
    glpi_user_id: int
    question: str  # reformulée si c'est la suite d'une discussion
    user_message: Optional[str] = None  # message tapé, s'il diffère
    answer_proposed: str
    source: Literal["kb", "web+llm"]
    user_status: Literal["proposed", "accepted", "rejected"]
    glpi_ticket_id: Optional[int] = None
    technician_solution: Optional[str] = None
    solved_by: Optional[int] = None
    web_sources: list[str] = []
    created_at: Optional[datetime] = None
    # Aide à la décision
    similar: list[SimilarItem] = []       # autres questions proches en attente
    served_qa: Optional[KbMatch] = None   # fiche KB servie (réponse refusée)
    closest_kb: Optional[KbMatch] = None  # fiche KB la plus proche


class ReviewApproveIn(BaseModel):
    """Le technicien peut corriger la question et/ou la réponse avant de
    l'enregistrer, remplacer la réponse d'une fiche existante plutôt que d'en
    créer une nouvelle, et traiter en même temps des questions similaires."""

    reviewer_id: int
    question: Optional[str] = Field(None, min_length=1, max_length=4000)
    answer: Optional[str] = Field(None, min_length=1)
    replace_qa_id: Optional[int] = None
    also_close: list[int] = []


class ReviewDiscardIn(BaseModel):
    reviewer_id: int
    also_close: list[int] = []


class KbItem(BaseModel):
    qa_id: int
    question: str
    answer: str
    source: Optional[str] = None
    validated_count: int = 0
    reviewed_by: Optional[int] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    glpi_kb_id: Optional[int] = None  # article GLPI d'origine (source « glpi »)


class KbPage(BaseModel):
    total: int
    items: list[KbItem]


class KbUpdateIn(BaseModel):
    editor_id: int
    question: Optional[str] = Field(None, min_length=1, max_length=4000)
    answer: Optional[str] = Field(None, min_length=1)


class KbImportOut(BaseModel):
    ok: bool = True
    created: int
    updated: int
    unchanged: int
    deleted: int
    ignored: int
    message: str
