from unittest.mock import MagicMock, patch

import pytest
from sqlalchemy import select

from chatbot.models.db import Conversation, Qa
from chatbot.services import glpi_kb
from chatbot.services.glpi import GlpiClient


def test_html_to_text_lists_links_and_encoded_html():
    # L'API GLPI renvoie le HTML encodé une fois de plus
    raw = ("&#60;p&#62;Intro&#60;/p&#62;&#60;ol&#62;&#60;li&#62;Ouvrez &#60;strong&#62;Edge&#60;/strong&#62;"
           "&#60;/li&#62;&#60;li&#62;Menu &#38;gt; Paramètres&#60;/li&#62;&#60;/ol&#62;")
    assert glpi_kb.html_to_text(raw) == "Intro\n1. Ouvrez Edge\n2. Menu > Paramètres"
    html = ('<ul>\n  <li>\n    Un\n    <ol><li>sous A</li></ol>\n  </li>\n  <li>Deux<br>suite</li>\n</ul>'
            '<p><a href="https://x.fr/aide">la page d\'aide</a>, <a href="https://y.fr">y.fr</a>'
            '<img src="/front/document.send.php?docid=1"></p><script>alert(1)</script>')
    assert glpi_kb.html_to_text(html) == (
        "• Un\n  1. sous A\n• Deux\nsuite\nla page d'aide (https://x.fr/aide), y.fr"
    )


def _article(id, name="Titre", answer="<p>Réponse</p>", is_faq=1,
             date_mod="2026-01-01 10:00:00", **kw):
    return {"id": id, "name": name, "answer": answer, "is_faq": is_faq,
            "date_mod": date_mod, "begin_date": None, "end_date": None, **kw}


def _sync(db, articles, vec):
    with patch("chatbot.services.glpi.list_kb_articles", return_value=articles), \
         patch("chatbot.services.glpi_kb.embed_many",
               side_effect=lambda texts: [vec] * len(texts)) as emb:
        return glpi_kb.sync(db), emb


def _imported(db):
    return {qa.glpi_kb_id: qa for qa in db.scalars(select(Qa).where(Qa.glpi_kb_id.is_not(None)))}


def test_sync_creates_only_published_faq_articles(db, vec):
    r, emb = _sync(db, [
        _article(1, "Teams sur Ubuntu"),
        _article(2, "Procédure interne", is_faq=0),
        _article(3, "Ancienne note", end_date="2020-01-01 00:00:00"),
        _article(4, "À venir", begin_date="2999-01-01 00:00:00"),
        _article(5, "Vide", answer="<p><img src='x'></p>"),
    ], vec)
    assert (r.created, r.ignored) == (1, 4)
    qa = _imported(db)[1]
    assert (qa.question, qa.answer, qa.source) == ("Teams sur Ubuntu", "Réponse", "glpi")
    assert emb.call_count == 1  # un seul appel d'embeddings pour tout l'import


def test_sync_updates_only_changed_articles_and_keeps_local_edits(db, vec):
    _sync(db, [_article(1, "Teams"), _article(2, "Wifi")], vec)
    _imported(db)[2].answer = "Corrigée par un technicien"
    db.commit()

    r, emb = _sync(db, [
        _article(1, "Teams", answer="<p>Nouvelle</p>", date_mod="2026-02-01 10:00:00"),
        _article(2, "Wifi"),  # inchangé dans GLPI
    ], vec)
    assert (r.created, r.updated, r.unchanged) == (0, 1, 1)
    qas = _imported(db)
    assert qas[1].answer == "Nouvelle" and qas[1].updated_at is not None
    assert qas[2].answer == "Corrigée par un technicien"
    emb.assert_not_called()  # titre identique : pas de nouvel embedding


def test_sync_reembeds_renamed_article(db, vec):
    _sync(db, [_article(1, "Teams")], vec)
    r, emb = _sync(db, [_article(1, "Teams sur Linux", date_mod="2026-03-01 10:00:00")], vec)
    assert r.updated == 1 and emb.call_args.args[0] == ["Teams sur Linux"]
    assert _imported(db)[1].question == "Teams sur Linux"


def test_sync_deletes_removed_articles_but_not_other_entries(db, vec):
    manual = Qa(question="Manuelle", answer="A", source="manual", embedding=vec)
    db.add(manual)
    db.commit()
    _sync(db, [_article(1, "Teams"), _article(2, "Wifi")], vec)
    conv = Conversation(glpi_user_id=1, question="q", answer_proposed="a", source="kb",
                        qa_id=_imported(db)[2].id, status="accepted")
    db.add(conv)
    db.commit()

    r, _ = _sync(db, [_article(1, "Teams"), _article(2, "Wifi", is_faq=0)], vec)
    assert r.deleted == 1
    assert set(_imported(db)) == {1}
    assert db.get(Qa, manual.id) is not None
    db.refresh(conv)
    assert conv.qa_id is None


def test_sync_glpi_error_changes_nothing(db, vec):
    _sync(db, [_article(1, "Teams")], vec)
    with patch("chatbot.services.glpi.list_kb_articles", side_effect=RuntimeError("down")):
        with pytest.raises(RuntimeError):
            glpi_kb.sync(db)
    assert set(_imported(db)) == {1}


def _response(items, total):
    r = MagicMock()
    r.json.return_value = items
    r.content = b"x" if items else b""
    r.headers = {"Content-Range": f"0-0/{total}"}
    return r


def test_list_kb_articles_reads_all_pages():
    client = GlpiClient()
    pages = [_response([{"id": 1}, {"id": 2}], 3), _response([{"id": 3}], 3)]
    with patch.object(client, "_get", side_effect=pages) as get:
        assert [a["id"] for a in client.list_kb_articles(page_size=2)] == [1, 2, 3]
    assert [c.args[1]["range"] for c in get.call_args_list] == ["0-1", "2-3"]
