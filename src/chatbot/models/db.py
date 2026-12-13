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
    source = Column(String(20), default="manual")  # manual | web+llm | ticket | glpi
    embedding = Column(Vector(settings.embeddings_dim), nullable=False)
    validated_count = Column(Integer, default=0)  # nb d'utilisateurs satisfaits
    reviewed_by = Column(Integer)  # id GLPI du technicien qui l'a validée
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime)
    # Fiche importée de la base de connaissances GLPI : id de l'article et date
    # de sa dernière modification dans GLPI (pour ne réimporter que les changements)
    glpi_kb_id = Column(Integer, unique=True)
    glpi_date_mod = Column(DateTime)


class Conversation(Base):
    """Une question posée au chatbot et son cycle de vie.

    status (décision de l'utilisateur) :
        proposed  -> réponse affichée, en attente de l'avis de l'utilisateur
        accepted  -> l'utilisateur dit que ça résout son problème
        rejected  -> l'utilisateur refuse : un ticket GLPI est ouvert

    review_status (décision du technicien) :
        NULL      -> pas concernée (réponse KB acceptée, ou pas encore d'avis)
        pending   -> à relire : nouvelle réponse web+llm (acceptée ou refusée),
                     ou ticket résolu par un technicien (solution à capitaliser)
        approved  -> ajoutée à la base de connaissances (ou fiche mise à jour)
        discarded -> écartée par le technicien
        merged    -> traitée avec une question similaire (merged_into)
    """

    __tablename__ = "conversation"

    id = Column(Integer, primary_key=True)
    glpi_user_id = Column(Integer, nullable=False)
    question = Column(Text, nullable=False)  # message tel que tapé
    # Suite d'une conversation : tour précédent, et question reformulée pour
    # être compréhensible seule (« ça ne marche toujours pas » ->
    # « Teams ne se lance toujours pas sur Ubuntu après réinstallation »).
    parent_id = Column(Integer, ForeignKey("conversation.id", ondelete="SET NULL"))
    standalone_question = Column(Text)
    answer_proposed = Column(Text)
    source = Column(String(20))  # kb | web+llm
    qa_id = Column(Integer, ForeignKey("qa.id", ondelete="SET NULL"))
    web_sources = Column(Text)  # URLs utilisées, une par ligne
    status = Column(String(20), default="proposed", nullable=False)
    glpi_ticket_id = Column(Integer)
    review_status = Column(String(20))
    reviewed_by = Column(Integer)
    reviewed_at = Column(DateTime)
    merged_into = Column(Integer)  # conversation retenue lors d'un regroupement
    # Solution saisie par le technicien dans le ticket GLPI (texte brut)
    technician_solution = Column(Text)
    solved_by = Column(Integer)
    # Embedding de la question : doublons en relecture, fiche KB la plus proche
    question_embedding = Column(Vector(settings.embeddings_dim))
    # Temps de réponse du chatbot (ms), pour le tableau de bord
    response_ms = Column(Integer)
    created_at = Column(DateTime, server_default=func.now())

    @property
    def search_question(self) -> str:
        """Question compréhensible sans l'historique (recherche, relecture)."""
        return self.standalone_question or self.question
