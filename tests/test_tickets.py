import pytest
from fastapi import HTTPException

from chatbot.api.tickets import SolutionIn, ticket_solution
from chatbot.models.db import Conversation


def _conv(db, **kw):
    c = Conversation(glpi_user_id=1, question="Q?", answer_proposed="A.",
                     status="rejected", glpi_ticket_id=77, **kw)
    db.add(c)
    db.commit()
    return c


def test_solution_reopens_review_even_if_discarded(db):
    conv = _conv(db, source="web+llm", review_status="discarded", reviewed_by=4)
    out = ticket_solution(77, SolutionIn(content=" Remplacer la lampe. ", solver_id=4), db=db)
    assert out.ok
    assert conv.review_status == "pending"
    assert conv.technician_solution == "Remplacer la lampe."
    assert conv.solved_by == 4 and conv.reviewed_by is None


def test_solution_on_kb_answer_goes_to_review(db):
    conv = _conv(db, source="kb", review_status=None)
    ticket_solution(77, SolutionIn(content="S", solver_id=4), db=db)
    assert conv.review_status == "pending"


def test_solution_keeps_approved(db):
    conv = _conv(db, source="web+llm", review_status="approved")
    ticket_solution(77, SolutionIn(content="S", solver_id=4), db=db)
    assert conv.review_status == "approved" and conv.technician_solution == "S"


def test_unknown_ticket_is_404(db):
    with pytest.raises(HTTPException) as e:
        ticket_solution(999999, SolutionIn(content="S", solver_id=4), db=db)
    assert e.value.status_code == 404


def test_clean_solution():
    from chatbot.api.tickets import _clean_solution

    raw = "Procédure :\n\n\n\t* Désinstaller.\n\t* Réinstaller.  \n"
    assert _clean_solution(raw) == "Procédure :\n\n• Désinstaller.\n• Réinstaller."
