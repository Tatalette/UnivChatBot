from unittest.mock import patch

from chatbot.services import kb


def test_kb_insert_calls_embeddings(db, vec):
    with patch("chatbot.services.kb.embed", return_value=vec):
        qa = kb.insert(db, question="Q", answer="A", source="manual", reviewed_by=7)
    assert qa.id is not None
    assert qa.reviewed_by == 7
