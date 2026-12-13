from datetime import datetime, timedelta

from chatbot.api.stats import stats
from chatbot.models.db import Conversation, Qa


def _conv(db, source, status, qa=None, ms=None, days_ago=0, ticket=None, review=None):
    c = Conversation(glpi_user_id=1, question=f"q {source} {status}", answer_proposed="a",
                     source=source, status=status, qa_id=qa.id if qa else None,
                     response_ms=ms, glpi_ticket_id=ticket, review_status=review,
                     created_at=datetime.now() - timedelta(days=days_ago))
    db.add(c)
    return c


def test_stats_counts_rates_and_latency(db, vec):
    # La base peut contenir d'autres conversations : on compare avant / après
    before = stats(days=7, db=db)
    qa = Qa(question="Fiche VPN", answer="A", source="manual", embedding=vec)
    db.add(qa)
    db.flush()
    _conv(db, "kb", "accepted", qa, ms=300)
    _conv(db, "kb", "accepted", qa, ms=500)
    _conv(db, "kb", "rejected", qa, ms=400, ticket=11)
    _conv(db, "web+llm", "accepted", ms=20_000, review="pending")
    _conv(db, "web+llm", "proposed", ms=30_000)
    _conv(db, "web+llm", "accepted", ms=25_000, days_ago=10)  # hors période
    db.flush()
    after = stats(days=7, db=db)

    def delta(path):
        a, b = after, before
        for k in path:
            a, b = a[k], b[k]
        return a - b

    assert delta(["totals", "questions"]) == 5
    assert delta(["totals", "accepted"]) == 3
    assert delta(["totals", "rejected"]) == 1
    assert delta(["totals", "tickets"]) == 1
    assert delta(["by_source", "kb", "questions"]) == 3
    assert delta(["by_source", "web", "no_feedback"]) == 1
    assert delta(["review", "pending"]) == 1
    assert sum(d["kb"] + d["web"] for d in after["per_day"]) - \
        sum(d["kb"] + d["web"] for d in before["per_day"]) == 5
    assert len(after["per_day"]) == 7  # jours sans question compris
    top = {q["qa_id"]: q for q in after["top_qa"]}
    assert top[qa.id]["resolved"] == 2 and top[qa.id]["rejected"] == 1


def test_stats_rates_on_isolated_period(db):
    # Période d'un jour, on vérifie la cohérence des taux calculés
    out = stats(days=1, db=db)
    t = out["totals"]
    if t["accepted"] + t["rejected"]:
        assert t["resolution_rate"] == round(t["accepted"] / (t["accepted"] + t["rejected"]), 3)
    else:
        assert t["resolution_rate"] is None
    assert len(out["per_day"]) == 1
