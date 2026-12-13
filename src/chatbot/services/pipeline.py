import logging
import time

from fastapi import HTTPException
from sqlalchemy.orm import Session

from chatbot.config import settings
from chatbot.models.db import Conversation, Qa
from chatbot.models.schemas import AskOut
from chatbot.services import embeddings, kb, llm, web_pages, web_search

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
    """Recherche web, lecture des pages, sélection des meilleurs passages.
    Retourne (contexte pour le LLM, URLs utilisées)."""
    t0 = time.perf_counter()
    results = web_search.search(question, n=settings.web_top_n)
    t1 = time.perf_counter()
    if not results:
        return "(aucun résultat web trouvé)", []

    collected = web_pages.collect_passages(results)
    t2 = time.perf_counter()
    passages = web_pages.best_passages(question, collected, settings.rerank_top_k)
    log.info(
        "Web : recherche %.1fs, lecture %d pages %.1fs, classement %d passages %.1fs",
        t1 - t0, len(results), t2 - t1, len(collected), time.perf_counter() - t2,
    )
    if not passages:
        return "(aucun résultat web exploitable)", []

    # Numérotation par page (plusieurs passages d'une même page = même [n])
    urls: list[str] = []
    for p in passages:
        if p.url not in urls:
            urls.append(p.url)
    context = "\n\n---\n\n".join(
        f"[{urls.index(p.url) + 1}] {p.title}\n{p.text}\nSource : {p.url}"
        for p in passages
    )
    return context, urls


def ask(db: Session, question: str, glpi_user_id: int) -> AskOut:
    question = question.strip()

    # 1. Base de connaissances (réponses validées par un technicien)
    t0 = time.perf_counter()
    candidates, qvec = _search_kb(db, question)
    top_qa = _match_kb(question, candidates)
    log.info(
        "KB : %.1fs (meilleur score %s)", time.perf_counter() - t0,
        f"{candidates[0][1]:.2f}" if candidates else "-",
    )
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
    t0 = time.perf_counter()
    try:
        answer = llm.generate(question, context)
    except Exception as e:
        log.error("LLM indisponible : %s", e)
        raise HTTPException(
            503, "Le service d'IA est momentanément indisponible. Réessayez plus tard."
        )
    log.info("LLM : %.1fs, %d caractères de contexte", time.perf_counter() - t0, len(context))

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
