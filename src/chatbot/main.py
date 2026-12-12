import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from sqlalchemy import text

from chatbot.api import ask, health, reject, review, validate
from chatbot.config import settings
from chatbot.db.session import engine
from chatbot.models.db import Base

logging.basicConfig(level=logging.INFO)
log = logging.getLogger(__name__)

# pgvector n'indexe pas (ivfflat/hnsw) au-delà de 2000 dimensions
MAX_INDEXED_DIM = 2000


def _sync_embedding_dim(conn) -> None:
    """Aligne la colonne qa.embedding sur EMBEDDINGS_DIM (changement de
    modèle d'embeddings). Possible seulement si la KB est vide : sinon les
    vecteurs existants seraient incompatibles avec le nouveau modèle."""
    current = conn.execute(text(
        "SELECT atttypmod FROM pg_attribute "
        "WHERE attrelid = 'qa'::regclass AND attname = 'embedding'"
    )).scalar()
    wanted = settings.embeddings_dim
    if current == wanted:
        return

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


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Extension pgvector + tables (idempotent)
    with engine.begin() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
    Base.metadata.create_all(bind=engine)

    with engine.begin() as conn:
        _sync_embedding_dim(conn)
        # Index vectoriel si la dimension le permet (ex. bge-m3 : 1024).
        # Au-delà (bge-multilingual-gemma2 : 3584), parcours exact.
        if settings.embeddings_dim <= MAX_INDEXED_DIM:
            conn.execute(text(
                "CREATE INDEX IF NOT EXISTS qa_embedding_hnsw "
                "ON qa USING hnsw (embedding vector_cosine_ops)"
            ))
    yield


app = FastAPI(title="Chatbot GLPI", version="0.3.0", lifespan=lifespan)

app.include_router(health.router, tags=["health"])
app.include_router(ask.router, tags=["utilisateur"])
app.include_router(validate.router, tags=["utilisateur"])
app.include_router(reject.router, tags=["utilisateur"])
app.include_router(review.router, tags=["technicien"])
