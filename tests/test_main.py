import pytest
from sqlalchemy import text

from chatbot import main
from chatbot.config import settings


def test_sync_dim_alters_empty_table(db, monkeypatch):
    conn = db.connection()
    conn.execute(text("DELETE FROM conversation"))
    conn.execute(text("DELETE FROM qa"))
    conn.execute(text("DROP INDEX IF EXISTS qa_embedding_hnsw"))
    conn.execute(text("ALTER TABLE qa ALTER COLUMN embedding TYPE vector(3)"))
    main._sync_embedding_dim(conn)
    dim = conn.execute(text(
        "SELECT atttypmod FROM pg_attribute WHERE attrelid='qa'::regclass AND attname='embedding'"
    )).scalar()
    assert dim == settings.embeddings_dim


def test_sync_dim_refuses_non_empty_table(db, monkeypatch, vec):
    from chatbot.models.db import Qa

    db.add(Qa(question="Q", answer="A", embedding=vec))
    db.flush()
    monkeypatch.setattr(main.settings, "embeddings_dim", settings.embeddings_dim + 1)
    with pytest.raises(RuntimeError, match="Vider la table qa"):
        main._sync_embedding_dim(db.connection())
