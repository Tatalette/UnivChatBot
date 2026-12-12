import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from sqlalchemy import text

from chatbot.api import ask, health, reject, review, validate
from chatbot.db.session import engine
from chatbot.models.db import Base

logging.basicConfig(level=logging.INFO)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Crée l'extension pgvector et les tables si elles n'existent pas (idempotent).
    # Pas d'index vectoriel : pgvector n'indexe pas au-delà de 2000 dimensions
    # (bge-multilingual-gemma2 en produit 3584) et un parcours exact reste
    # rapide pour une base de quelques milliers de Q/R.
    with engine.begin() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(title="Chatbot GLPI", version="0.2.0", lifespan=lifespan)

app.include_router(health.router, tags=["health"])
app.include_router(ask.router, tags=["utilisateur"])
app.include_router(validate.router, tags=["utilisateur"])
app.include_router(reject.router, tags=["utilisateur"])
app.include_router(review.router, tags=["technicien"])
