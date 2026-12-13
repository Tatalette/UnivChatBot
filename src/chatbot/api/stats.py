"""Statistiques pour le tableau de bord des techniciens (page « Statistiques
chatbot » du plugin GLPI). Les politesses (« Bonjour ») ne sont pas
enregistrées, donc pas comptées."""
from datetime import date, datetime, time, timedelta

from fastapi import APIRouter, Depends, Query
from sqlalchemy import text
from sqlalchemy.orm import Session

from chatbot.db.session import get_db

router = APIRouter(prefix="/stats")

_PER_DAY = text("""
    SELECT d::date AS day,
           COUNT(c.id) FILTER (WHERE c.source = 'kb')      AS kb,
           COUNT(c.id) FILTER (WHERE c.source = 'web+llm') AS web
    FROM generate_series(CAST(:since AS date), CAST(:today AS date), interval '1 day') d
    LEFT JOIN conversation c ON c.created_at::date = d::date
    GROUP BY d ORDER BY d
""")

_BY_SOURCE = text("""
    SELECT source,
           COUNT(*)                                    AS questions,
           COUNT(*) FILTER (WHERE status = 'accepted') AS accepted,
           COUNT(*) FILTER (WHERE status = 'rejected') AS rejected,
           COUNT(*) FILTER (WHERE status = 'proposed') AS no_feedback,
           COUNT(*) FILTER (WHERE glpi_ticket_id IS NOT NULL) AS tickets,
           percentile_cont(0.5) WITHIN GROUP (ORDER BY response_ms) AS median_ms,
           percentile_cont(0.9) WITHIN GROUP (ORDER BY response_ms) AS p90_ms
    FROM conversation
    WHERE created_at >= :since AND source IN ('kb', 'web+llm')
    GROUP BY source
""")

_TOP_QA = text("""
    SELECT q.id AS qa_id, q.question, q.source,
           COUNT(*) FILTER (WHERE c.status = 'accepted') AS resolved,
           COUNT(*) FILTER (WHERE c.status = 'rejected') AS rejected
    FROM conversation c JOIN qa q ON q.id = c.qa_id
    WHERE c.created_at >= :since
    GROUP BY q.id, q.question, q.source
    HAVING COUNT(*) FILTER (WHERE c.status = 'accepted') > 0
    ORDER BY resolved DESC, q.id
    LIMIT 5
""")

_KB = text("""
    SELECT source, COUNT(*) AS total,
           COUNT(*) FILTER (WHERE created_at >= :since) AS added
    FROM qa GROUP BY source ORDER BY total DESC
""")

_REVIEW = text("""
    SELECT COUNT(*) FILTER (WHERE review_status = 'pending') AS pending,
           COUNT(*) FILTER (WHERE review_status = 'approved'  AND reviewed_at >= :since) AS approved,
           COUNT(*) FILTER (WHERE review_status = 'discarded' AND reviewed_at >= :since) AS discarded,
           COUNT(*) FILTER (WHERE review_status = 'merged'    AND reviewed_at >= :since) AS merged
    FROM conversation
""")

_RECENT_REJECTED = text("""
    SELECT id AS conversation_id, COALESCE(standalone_question, question) AS question,
           glpi_ticket_id, created_at
    FROM conversation
    WHERE status = 'rejected' AND created_at >= :since
    ORDER BY created_at DESC LIMIT 5
""")


def _rate(part: int, whole: int) -> float | None:
    return round(part / whole, 3) if whole else None


@router.get("")
def stats(days: int = Query(30, ge=1, le=365), db: Session = Depends(get_db)) -> dict:
    today = date.today()
    since_day = today - timedelta(days=days - 1)
    since = datetime.combine(since_day, time.min)
    p = {"since": since, "today": today}

    per_day = [
        {"date": r.day.isoformat(), "kb": r.kb, "web": r.web}
        for r in db.execute(_PER_DAY, {"since": since_day, "today": today})
    ]

    sources = {}
    for r in db.execute(_BY_SOURCE, p):
        sources[r.source] = {
            "questions": r.questions,
            "accepted": r.accepted,
            "rejected": r.rejected,
            "no_feedback": r.no_feedback,
            "tickets": r.tickets,
            "resolution_rate": _rate(r.accepted, r.accepted + r.rejected),
            "median_ms": round(r.median_ms) if r.median_ms is not None else None,
            "p90_ms": round(r.p90_ms) if r.p90_ms is not None else None,
        }
    empty = {"questions": 0, "accepted": 0, "rejected": 0, "no_feedback": 0, "tickets": 0,
             "resolution_rate": None, "median_ms": None, "p90_ms": None}
    kb, web = sources.get("kb", dict(empty)), sources.get("web+llm", dict(empty))

    questions = kb["questions"] + web["questions"]
    accepted = kb["accepted"] + web["accepted"]
    rejected = kb["rejected"] + web["rejected"]
    review = db.execute(_REVIEW, p).one()

    return {
        "days": days,
        "since": since_day.isoformat(),
        "totals": {
            "questions": questions,
            "accepted": accepted,
            "rejected": rejected,
            "no_feedback": kb["no_feedback"] + web["no_feedback"],
            "tickets": kb["tickets"] + web["tickets"],
            # Parmi les réponses qui ont reçu un avis : part résolue sans technicien
            "resolution_rate": _rate(accepted, accepted + rejected),
            # Part des questions servies par la base (sans LLM ni web)
            "kb_share": _rate(kb["questions"], questions),
        },
        "by_source": {"kb": kb, "web": web},
        "per_day": per_day,
        "top_qa": [dict(r._mapping) for r in db.execute(_TOP_QA, p)],
        "kb": {
            "by_source": [dict(r._mapping) for r in db.execute(_KB, p)],
        },
        "review": dict(review._mapping),
        "recent_rejected": [
            {**dict(r._mapping), "created_at": r.created_at.isoformat(timespec="minutes")}
            for r in db.execute(_RECENT_REJECTED, p)
        ],
    }
