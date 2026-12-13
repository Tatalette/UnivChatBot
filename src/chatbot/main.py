import logging
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from sqlalchemy import text

from chatbot.api import ask, health, kb_admin, reject, review, stats, tickets, validate
from chatbot.api.security import WEAK_KEYS, require_api_key
from chatbot.config import settings
from chatbot.db.session import engine
from chatbot.models.db import Base

logging.basicConfig(level=logging.INFO)
log = logging.getLogger(__name__)

# pgvector n'indexe pas (ivfflat/hnsw) au-delà de 2000 dimensions
MAX_INDEXED_DIM = 2000

# Colonnes ajoutées après la création initiale des tables (create_all ne
# modifie pas une table existante). Idempotent.
MIGRATIONS = [
    "ALTER TABLE qa ADD COLUMN IF NOT EXISTS updated_at TIMESTAMP",
    "ALTER TABLE qa ADD COLUMN IF NOT EXISTS glpi_kb_id INTEGER",
    "ALTER TABLE qa ADD COLUMN IF NOT EXISTS glpi_date_mod TIMESTAMP",
    "CREATE UNIQUE INDEX IF NOT EXISTS qa_glpi_kb_id_key ON qa (glpi_kb_id)",
    "ALTER TABLE conversation ADD COLUMN IF NOT EXISTS merged_into INTEGER",
    "ALTER TABLE conversation ADD COLUMN IF NOT EXISTS technician_solution TEXT",
    "ALTER TABLE conversation ADD COLUMN IF NOT EXISTS solved_by INTEGER",
    "ALTER TABLE conversation ADD COLUMN IF NOT EXISTS question_embedding vector({dim})",
    "ALTER TABLE conversation ADD COLUMN IF NOT EXISTS parent_id INTEGER "
    "REFERENCES conversation(id) ON DELETE SET NULL",
    "ALTER TABLE conversation ADD COLUMN IF NOT EXISTS standalone_question TEXT",
    "ALTER TABLE conversation ADD COLUMN IF NOT EXISTS response_ms INTEGER",
    "CREATE INDEX IF NOT EXISTS conversation_created_idx ON conversation (created_at)",
    "CREATE INDEX IF NOT EXISTS conversation_ticket_idx ON conversation (glpi_ticket_id)",
    "CREATE INDEX IF NOT EXISTS conversation_review_idx ON conversation (review_status)",
]


def _column_dim(conn, table: str, column: str) -> int | None:
    return conn.execute(text(
        "SELECT atttypmod FROM pg_attribute "
        "WHERE attrelid = CAST(:t AS regclass) AND attname = :c"
    ), {"t": table, "c": column}).scalar()


def _sync_embedding_dim(conn) -> None:
    """Aligne les colonnes vectorielles sur EMBEDDINGS_DIM (changement de
    modèle d'embeddings).

    - qa.embedding : possible seulement si la KB est vide, sinon les vecteurs
      existants seraient incompatibles avec le nouveau modèle ;
    - conversation.question_embedding : sert uniquement à regrouper les
      questions en relecture, on peut l'effacer sans perte.
    """
    wanted = settings.embeddings_dim

    current = _column_dim(conn, "qa", "embedding")
    if current != wanted:
        count = conn.execute(text("SELECT count(*) FROM qa")).scalar()
        if count:
            raise RuntimeError(
                f"La KB contient {count} Q/R encodées en {current} dimensions, "
                f"mais EMBEDDINGS_DIM={wanted}. Vider la table qa (ou revenir à "
                f"l'ancien modèle d'embeddings) avant de changer de modèle."
            )
        log.info("KB vide : colonne embedding passée de %s à %s dimensions", current, wanted)
        conn.execute(text("DROP INDEX IF EXISTS qa_embedding_hnsw"))
        conn.execute(text(f"ALTER TABLE qa ALTER COLUMN embedding TYPE vector({wanted})"))

    current = _column_dim(conn, "conversation", "question_embedding")
    if current is not None and current != wanted:
        log.info("Embeddings des conversations effacés (%s -> %s dimensions)", current, wanted)
        conn.execute(text("UPDATE conversation SET question_embedding = NULL"))
        conn.execute(text(
            f"ALTER TABLE conversation ALTER COLUMN question_embedding TYPE vector({wanted})"
        ))


@asynccontextmanager
async def lifespan(app: FastAPI):
    if settings.chatbot_api_key in WEAK_KEYS or len(settings.chatbot_api_key) < 16:
        raise RuntimeError(
            "CHATBOT_API_KEY absente ou trop faible (16 caractères minimum) : "
            "générez-en une avec  python -c \"import secrets; print(secrets.token_urlsafe(32))\""
        )
    # Extension pgvector + tables (idempotent)
    with engine.begin() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
    Base.metadata.create_all(bind=engine)

    with engine.begin() as conn:
        for sql in MIGRATIONS:
            conn.execute(text(sql.format(dim=settings.embeddings_dim)))
        _sync_embedding_dim(conn)
        # Index vectoriel si la dimension le permet (ex. bge-m3 : 1024).
        # Au-delà (bge-multilingual-gemma2 : 3584), parcours exact.
        if settings.embeddings_dim <= MAX_INDEXED_DIM:
            conn.execute(text(
                "CREATE INDEX IF NOT EXISTS qa_embedding_hnsw "
                "ON qa USING hnsw (embedding vector_cosine_ops)"
            ))
    yield


app = FastAPI(title="Chatbot GLPI", version="0.4.0", lifespan=lifespan)

app.include_router(health.router, tags=["health"])  # public : supervision
_protected = [Depends(require_api_key)]
app.include_router(ask.router, tags=["utilisateur"], dependencies=_protected)
app.include_router(validate.router, tags=["utilisateur"], dependencies=_protected)
app.include_router(reject.router, tags=["utilisateur"], dependencies=_protected)
app.include_router(review.router, tags=["technicien"], dependencies=_protected)
app.include_router(kb_admin.router, tags=["technicien"], dependencies=_protected)
app.include_router(stats.router, tags=["technicien"], dependencies=_protected)
app.include_router(tickets.router, tags=["glpi"], dependencies=_protected)
