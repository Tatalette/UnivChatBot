import logging
import time

from fastapi import HTTPException
from sqlalchemy.orm import Session

from chatbot.config import settings
from chatbot.models.db import Conversation, Qa
from chatbot.models.schemas import AskOut
from chatbot.services import embeddings, kb, llm, smalltalk, web_pages, web_search

log = logging.getLogger(__name__)

# Tours précédents donnés au LLM (reformulation et réponse)
MAX_HISTORY_TURNS = 3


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


def _build_context(question: str, exclude_urls: set[str] = frozenset()) -> tuple[str, list[str]]:
    """Recherche web, lecture des pages, sélection des meilleurs passages.
    `exclude_urls` : pages déjà utilisées plus tôt dans la discussion.
    Retourne (contexte pour le LLM, URLs utilisées)."""
    t0 = time.perf_counter()
    results = web_search.search(question, n=settings.web_top_n)
    results = [r for r in results if r["url"] not in exclude_urls]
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


def previous_turns(db: Session, conv: Conversation | None, limit: int) -> list[Conversation]:
    """`conv` et les tours qui le précèdent dans la discussion, du plus ancien
    au plus récent (`limit` au plus)."""
    turns: list[Conversation] = []
    seen: set[int] = set()
    while conv is not None and len(turns) < limit and conv.id not in seen:
        seen.add(conv.id)
        turns.append(conv)
        conv = db.get(Conversation, conv.parent_id) if conv.parent_id else None
    return turns[::-1]


def _standalone(history: list[tuple[str, str]], question: str, parent: Conversation) -> str:
    """Reformule une suite de discussion en question autonome. Si le LLM ne
    répond pas : question précédente + nouveau message (mieux que rien)."""
    t0 = time.perf_counter()
    try:
        standalone = llm.rewrite_question(history, question)
    except Exception as e:
        log.warning("Reformulation impossible (%s)", e)
        standalone = f"{parent.search_question} {question}"
    log.info("Reformulation : %.1fs, « %s » -> « %s »", time.perf_counter() - t0, question, standalone)
    return standalone


def ask(db: Session, question: str, glpi_user_id: int, parent_id: int | None = None) -> AskOut:
    started = time.perf_counter()
    question = question.strip()

    # 0. Simple politesse : réponse immédiate, rien n'est enregistré
    canned = smalltalk.reply(question)
    if canned:
        return AskOut(status="chat", answer=canned, source="chat")

    # Suite d'une discussion : historique + question reformulée
    parent = None
    history: list[tuple[str, str]] = []
    served: set[int] = set()
    used_urls: set[str] = set()
    search_q = question
    if parent_id is not None:
        parent = db.get(Conversation, parent_id)
        if parent is None or parent.glpi_user_id != glpi_user_id:
            raise HTTPException(404, "Conversation introuvable")
        turns = previous_turns(db, parent, MAX_HISTORY_TURNS)
        history = [(t.question, t.answer_proposed or "") for t in turns]
        # Une fiche déjà proposée dans la discussion n'a pas suffi : ne pas la
        # resservir, chercher autre chose
        served = {t.qa_id for t in turns if t.qa_id}
        # Idem pour les pages web : les relire redonnerait les mêmes étapes
        # (le LLM les répète malgré la consigne)
        used_urls = {u.strip() for t in turns for u in (t.web_sources or "").split("\n") if u.strip()}
        search_q = _standalone(history, question, parent)

    def save(**fields) -> Conversation:
        conv = Conversation(
            glpi_user_id=glpi_user_id,
            question=question,
            parent_id=parent.id if parent else None,
            standalone_question=search_q if search_q.lower() != question.lower() else None,
            status="proposed",
            question_embedding=qvec,
            response_ms=int((time.perf_counter() - started) * 1000),
            **fields,
        )
        db.add(conv)
        db.commit()
        db.refresh(conv)
        return conv

    # 1. Base de connaissances (réponses validées par un technicien)
    t0 = time.perf_counter()
    candidates, qvec = _search_kb(db, search_q)
    candidates = [(qa, score) for qa, score in candidates if qa.id not in served]
    top_qa = _match_kb(search_q, candidates)
    log.info(
        "KB : %.1fs (meilleur score %s)", time.perf_counter() - t0,
        f"{candidates[0][1]:.2f}" if candidates else "-",
    )
    if top_qa is not None:
        conv = save(answer_proposed=top_qa.answer, source="kb", qa_id=top_qa.id)
        return AskOut(
            status="found_in_kb",
            answer=top_qa.answer,
            source="kb",
            conversation_id=conv.id,
        )

    # 2. Recherche web + lecture des pages
    context, urls = _build_context(search_q, used_urls)

    # 3. Génération par le LLM
    t0 = time.perf_counter()
    try:
        answer = llm.generate(search_q, context, history)
    except Exception as e:
        log.error("LLM indisponible : %s", e)
        raise HTTPException(
            503, "Le service d'IA est momentanément indisponible. Réessayez plus tard."
        )
    log.info("LLM : %.1fs, %d caractères de contexte", time.perf_counter() - t0, len(context))

    # 4. Persistance : l'utilisateur va valider ou refuser cette proposition
    conv = save(answer_proposed=answer, source="web+llm", web_sources="\n".join(urls) or None)
    return AskOut(
        status="proposed",
        answer=answer,
        source="web+llm",
        conversation_id=conv.id,
        web_sources=urls,
    )
