from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import declarative_base
from pgvector.sqlalchemy import Vector

from chatbot.config import settings

Base = declarative_base()


class Qa(Base):
    """Base de connaissances : uniquement des Q/R validées par un technicien
    (ou insérées manuellement via scripts/seed_kb.py)."""

    __tablename__ = "qa"

    id = Column(Integer, primary_key=True)
    question = Column(Text, nullable=False)
    answer = Column(Text, nullable=False)
    source = Column(String(20), default="manual")  # manual | web+llm
    embedding = Column(Vector(settings.embeddings_dim), nullable=False)
    validated_count = Column(Integer, default=0)  # nb d'utilisateurs satisfaits
    reviewed_by = Column(Integer)  # id GLPI du technicien qui l'a validée
    created_at = Column(DateTime, server_default=func.now())


class Conversation(Base):
    """Une question posée au chatbot et son cycle de vie.

    status (décision de l'utilisateur) :
        proposed  -> réponse affichée, en attente de l'avis de l'utilisateur
        accepted  -> l'utilisateur dit que ça résout son problème
        rejected  -> l'utilisateur refuse : un ticket GLPI est ouvert

    review_status (décision du technicien, uniquement pour les nouvelles
    réponses web+llm, que l'utilisateur les ait acceptées ou refusées) :
        NULL      -> pas concernée (réponse issue de la KB, ou pas encore d'avis)
        pending   -> à relire par un technicien
        approved  -> ajoutée à la base de connaissances
        discarded -> écartée par le technicien
    """

    __tablename__ = "conversation"

    id = Column(Integer, primary_key=True)
    glpi_user_id = Column(Integer, nullable=False)
    question = Column(Text, nullable=False)
    answer_proposed = Column(Text)
    source = Column(String(20))  # kb | web+llm
    qa_id = Column(Integer, ForeignKey("qa.id", ondelete="SET NULL"))
    web_sources = Column(Text)  # URLs utilisées, une par ligne
    status = Column(String(20), default="proposed", nullable=False)
    glpi_ticket_id = Column(Integer)
    review_status = Column(String(20))
    reviewed_by = Column(Integer)
    reviewed_at = Column(DateTime)
    created_at = Column(DateTime, server_default=func.now())
