"""Import de la base de connaissances GLPI dans celle du chatbot.

Chaque article publié dans la FAQ GLPI devient une fiche (question = titre,
réponse = texte de l'article). L'import est une synchronisation :
- article nouveau        -> fiche créée ;
- article modifié        -> fiche mise à jour (date_mod de GLPI plus récente) ;
- article inchangé       -> fiche laissée telle quelle, même si un technicien
                            l'a corrigée dans le chatbot ;
- article supprimé, retiré de la FAQ ou dont la publication est terminée
                         -> fiche supprimée.
"""
import html
import logging
import re
from dataclasses import dataclass
from datetime import datetime
from html.parser import HTMLParser

from sqlalchemy import select
from sqlalchemy.orm import Session

from chatbot.config import settings
from chatbot.models.db import Qa
from chatbot.services import glpi
from chatbot.services.embeddings import embed_many

log = logging.getLogger(__name__)

_BLOCKS = {"p", "div", "h1", "h2", "h3", "h4", "h5", "h6", "tr", "table",
           "blockquote", "pre", "section", "article", "header", "footer", "hr"}
_SKIP = {"script", "style", "head", "title"}
_INDENT = "\x01"  # retrait des sous-listes (remplacé par 2 espaces à la fin)


class _TextExtractor(HTMLParser):
    """HTML d'un article -> texte brut lisible dans la bulle du chat :
    listes numérotées « 1. » ou à puces « • », liens « texte (url) »,
    images ignorées."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.lists: list[list] = []  # pile de [type, compteur]
        self.skip = 0
        self.href: str | None = None
        self.link_text = ""

    def handle_starttag(self, tag, attrs):
        if tag in _SKIP:
            self.skip += 1
        elif tag in _BLOCKS or tag == "br":
            self.parts.append("\n")
        elif tag in ("ol", "ul"):
            self.lists.append([tag, 0])
            self.parts.append("\n")
        elif tag == "li":
            indent = _INDENT * max(0, len(self.lists) - 1)
            if self.lists and self.lists[-1][0] == "ol":
                self.lists[-1][1] += 1
                self.parts.append(f"\n{indent}{self.lists[-1][1]}. ")
            else:
                self.parts.append(f"\n{indent}• ")
        elif tag in ("td", "th"):
            self.parts.append(" ")
        elif tag == "a":
            href = dict(attrs).get("href") or ""
            self.href = href if href.startswith(("http://", "https://")) else None
            self.link_text = ""

    def handle_endtag(self, tag):
        if tag in _SKIP:
            self.skip = max(0, self.skip - 1)
        elif tag in _BLOCKS:
            self.parts.append("\n")
        elif tag in ("ol", "ul") and self.lists:
            self.lists.pop()
            self.parts.append("\n")
        elif tag == "a" and self.href:
            text = self.link_text.strip().rstrip("/")
            # « teams.microsoft.com » : le texte est déjà l'adresse
            if text and text not in self.href:
                self.parts.append(f" ({self.href})")
            self.href = None

    def handle_data(self, data):
        if self.skip:
            return
        # Comme un navigateur : les retours à la ligne du code source HTML ne
        # comptent pas, seules les balises (p, br, li…) en créent
        data = re.sub(r"\s+", " ", data)
        self.parts.append(data)
        if self.href:
            self.link_text += data


def html_to_text(raw: str) -> str:
    """Texte brut d'un article GLPI. L'API renvoie le HTML encodé une fois de
    plus (« &#60;p&#62; ») : on le décode d'abord s'il n'y a aucune balise."""
    raw = raw or ""
    if "<" not in raw:
        raw = html.unescape(raw)
    parser = _TextExtractor()
    parser.feed(raw)
    parser.close()
    lines = []
    for line in "".join(parser.parts).split("\n"):
        line = re.sub(r" +", " ", line).strip()
        if line.strip(_INDENT).strip():
            lines.append(line.replace(_INDENT, "  "))
    return "\n".join(lines)


def _date(value) -> datetime | None:
    try:
        return datetime.fromisoformat(value) if value else None
    except ValueError:
        return None


def _published(article: dict, now: datetime) -> bool:
    begin, end = _date(article.get("begin_date")), _date(article.get("end_date"))
    return (begin is None or begin <= now) and (end is None or end > now)


@dataclass
class SyncResult:
    created: int = 0
    updated: int = 0
    unchanged: int = 0
    deleted: int = 0
    ignored: int = 0  # hors FAQ, hors période de publication ou vide

    @property
    def message(self) -> str:
        return (
            f"Import GLPI : {self.created} fiche(s) créée(s), {self.updated} mise(s) à jour, "
            f"{self.deleted} supprimée(s), {self.unchanged} inchangée(s), "
            f"{self.ignored} article(s) ignoré(s) (hors FAQ, non publiés ou vides)"
        )


def sync(db: Session) -> SyncResult:
    """Synchronise les fiches importées avec la base GLPI. Commit à la fin
    (tout ou rien : une erreur d'embeddings n'importe rien)."""
    now = datetime.now()
    result = SyncResult()

    wanted: dict[int, tuple[str, str, datetime | None]] = {}
    for article in glpi.list_kb_articles():
        if settings.glpi_kb_faq_only and not article.get("is_faq"):
            result.ignored += 1
            continue
        question = html.unescape(article.get("name") or "").strip()
        answer = html_to_text(article.get("answer") or "")
        if not _published(article, now) or not question or not answer:
            result.ignored += 1
            continue
        wanted[int(article["id"])] = (question, answer, _date(article.get("date_mod")))

    existing = {
        qa.glpi_kb_id: qa
        for qa in db.scalars(select(Qa).where(Qa.glpi_kb_id.is_not(None)))
    }

    # Articles à créer ou à mettre à jour ; embeddings calculés en un seul appel
    to_create: list[tuple[int, str, str, datetime | None]] = []
    to_update: list[tuple[Qa, str, str, datetime | None]] = []
    for kb_id, (question, answer, date_mod) in wanted.items():
        qa = existing.get(kb_id)
        if qa is None:
            to_create.append((kb_id, question, answer, date_mod))
        elif qa.glpi_date_mod is None or (date_mod and date_mod > qa.glpi_date_mod):
            to_update.append((qa, question, answer, date_mod))
        else:
            result.unchanged += 1

    texts = [q for _, q, _, _ in to_create] + [
        q for qa, q, _, _ in to_update if q != qa.question
    ]
    vectors = iter(embed_many(texts)) if texts else iter(())

    for kb_id, question, answer, date_mod in to_create:
        db.add(Qa(question=question, answer=answer, source="glpi", embedding=next(vectors),
                  glpi_kb_id=kb_id, glpi_date_mod=date_mod))
        result.created += 1
    for qa, question, answer, date_mod in to_update:
        if question != qa.question:
            qa.embedding = next(vectors)
            qa.question = question
        qa.answer = answer
        qa.glpi_date_mod = date_mod
        qa.updated_at = now
        result.updated += 1

    for kb_id, qa in existing.items():
        if kb_id not in wanted:
            db.delete(qa)  # conversation.qa_id passe à NULL
            result.deleted += 1

    db.commit()
    log.info(result.message)
    return result
