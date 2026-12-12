import logging

from fastapi import HTTPException
from sqlalchemy.orm import Session

from chatbot.config import settings
from chatbot.models.db import Conversation, Qa
from chatbot.models.schemas import AskOut
from chatbot.services import embeddings, kb, llm, reranker, web_search

log = logging.getLogger(__name__)


def _search_kb(db: Session, question: str):
    """Recherche dans la KB. Retourne (candidats, embedding de la question).
    Une panne du service d'embeddings ne doit pas empêcher de répondre : on
    passe alors directement à la recherche web."""
    try:
        qvec = embeddings.embed(question)
        return kb.search(db, question, top_k=settings.kb_top_k, qvec=qvec), qvec
    except Exception as e:
        log.warning("Recherche KB impossible (%s), on passe au web", e)
        db.rollback()
        return [], None


def _match_kb(question: str, candidates: list) -> "Qa | None":
    """Choisit la fiche de la KB qui répond à la question, ou None."""
    if not candidates:
        return None
    top_qa, top_score = candidates[0]
    if top_score >= settings.similarity_threshold:
        return top_qa

    shortlist = [
        qa for qa, score in candidates[: settings.kb_judge_top_k]
        if score >= settings.kb_candidate_threshold
    ]
    if not shortlist:
        return None
    try:
        idx = llm.choose_kb_entry(question, [(qa.question, qa.answer) for qa in shortlist])
    except Exception as e:
        log.warning("Vérification KB par le LLM impossible (%s)", e)
        return None
    return shortlist[idx] if idx is not None else None


def _build_context(question: str) -> tuple[str, list[str]]:
    """Recherche web + rerank. Retourne (contexte pour le LLM, URLs utilisées)."""
    results = web_search.search(question, n=settings.web_top_n)
    if not results:
        return "(aucun résultat web trouvé)", []

    docs = [f"{r['title']}\n{r['snippet']}" for r in results]
    try:
        ranked = reranker.rerank(question, docs, top_k=settings.rerank_top_k)
        order = [i for i, _ in ranked if 0 <= i < len(docs)]
    except Exception as e:
        log.warning("Reranker indisponible (%s), ordre du moteur conservé", e)
        order = []
    if not order:
        order = list(range(min(settings.rerank_top_k, len(docs))))

    context = "\n\n---\n\n".join(
        f"[{n}] {docs[i]}\nSource : {results[i]['url']}"
        for n, i in enumerate(order, 1)
    )
    urls = [results[i]["url"] for i in order if results[i]["url"]]
    return context, urls


def ask(db: Session, question: str, glpi_user_id: int) -> AskOut:
    question = question.strip()

    # 1. Base de connaissances (réponses validées par un technicien)
    candidates, qvec = _search_kb(db, question)
    top_qa = _match_kb(question, candidates)
    if top_qa is not None:
        conv = Conversation(
            glpi_user_id=glpi_user_id,
            question=question,
            answer_proposed=top_qa.answer,
            source="kb",
            qa_id=top_qa.id,
            status="proposed",
            question_embedding=qvec,
        )
        db.add(conv)
        db.commit()
        db.refresh(conv)
        return AskOut(
            status="found_in_kb",
            answer=top_qa.answer,
            source="kb",
            conversation_id=conv.id,
        )

    # 2. Recherche web + rerank
    context, urls = _build_context(question)

    # 3. Génération par le LLM
    try:
        answer = llm.generate(question, context)
    except Exception as e:
        log.error("LLM indisponible : %s", e)
        raise HTTPException(
            503, "Le service d'IA est momentanément indisponible. Réessayez plus tard."
        )

    # 4. Persistance : l'utilisateur va valider ou refuser cette proposition
    conv = Conversation(
        glpi_user_id=glpi_user_id,
        question=question,
        answer_proposed=answer,
        source="web+llm",
        web_sources="\n".join(urls) or None,
        status="proposed",
        question_embedding=qvec,
    )
    db.add(conv)
    db.commit()
    db.refresh(conv)

    return AskOut(
        status="proposed",
        answer=answer,
        source="web+llm",
        conversation_id=conv.id,
        web_sources=urls,
    )
