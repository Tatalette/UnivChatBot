"""Tests : nécessitent un PostgreSQL + pgvector accessible via DATABASE_URL
(SQLite est incompatible avec le type Vector). Lancement conseillé :

    docker compose run --rm -v ./tests:/app/tests chatbot pytest -q tests

Chaque test tourne dans une transaction annulée à la fin : la base n'est pas
modifiée (les commit() du code deviennent des savepoints).
"""
import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session

from chatbot.db.session import engine
from chatbot.models.db import Base


@pytest.fixture(scope="session", autouse=True)
def _schema():
    with engine.begin() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
    Base.metadata.create_all(bind=engine)


@pytest.fixture
def db():
    conn = engine.connect()
    trans = conn.begin()
    session = Session(bind=conn, join_transaction_mode="create_savepoint")
    try:
        yield session
    finally:
        session.close()
        trans.rollback()
        conn.close()


@pytest.fixture
def vec():
    from chatbot.config import settings

    return [0.1] * settings.embeddings_dim
