import logging
import re

import httpx

from chatbot.config import http_timeout, settings
from chatbot.services import safety

log = logging.getLogger(__name__)

SYSTEM_PROMPT = """Tu es TARS, l'assistant de support informatique de l'Université de Corse.
Tu aides les étudiants et le personnel à résoudre leurs problèmes techniques
(connexion, Wi-Fi, ENT, messagerie, impression, logiciels, matériel...).

Règles :
- Réponds en français en vouvoyant l'utilisateur, de manière concise : 7 étapes
  numérotées au maximum.
- Appuie-toi en priorité sur les extraits web fournis dans le contexte.
- Les extraits viennent souvent d'AUTRES établissements ou entreprises : n'en reprends
  jamais les identifiants, adresses, noms de comptes, de services ou de portails
  (ex. « compte UM », « login@univ-xxx.fr »). Parle de « votre identifiant
  universitaire » ou de « votre compte ENT » sans inventer de format.
- N'invente jamais d'adresse, de numéro, de nom de service ou de procédure propre à
  l'Université de Corse.
- Si le contexte est insuffisant, donne des vérifications génériques et sûres.
- Si tu ne sais pas, dis-le clairement et conseille de contacter un technicien.
- Ne demande jamais de mot de passe.
- Ne conseille jamais de désactiver une protection (double authentification,
  antivirus, pare-feu, mises à jour) : renvoie plutôt vers un technicien.
- Si la conversation montre que des étapes ont déjà été proposées sans succès,
  ne les répète pas : propose d'autres pistes, ou conseille un technicien.
- Écris en texte brut : pas de Markdown (ni **gras**, ni titres #).
"""

# Les réponses précédentes sont tronquées dans l'historique : le contexte
# d'Ollama est limité à 4096 jetons (extraits web + historique + réponse).
HISTORY_ANSWER_CHARS = 700


_THINK = re.compile(r"<think>.*?(</think>|$)", re.DOTALL)


def _strip_thinking(text: str) -> str:
    """Retire le raisonnement que les modèles « thinking » (Qwen 3...)
    peuvent laisser dans la réponse, même vide : <think>\n\n</think>."""
    return _THINK.sub("", text or "").strip()


def _plain_text(text: str) -> str:
    """Retire le Markdown que le modèle produit malgré la consigne
    (la bulle du chat affiche du texte brut)."""
    text = re.sub(r"\*\*(.+?)\*\*", r"\1", text)
    text = re.sub(r"__(.+?)__", r"\1", text)
    text = re.sub(r"^#{1,6}\s*", "", text, flags=re.MULTILINE)
    text = re.sub(r"^(\s*)[*-]\s+", r"\1• ", text, flags=re.MULTILINE)
    text = re.sub(r"`([^`\n]+)`", r"\1", text)
    # « 1 Vérifiez » -> « 1. Vérifiez », seulement s'il y a une vraie liste
    # d'étapes (une ligne isolée « 5 Go de RAM… » n'en est pas une)
    step = re.compile(r"^(\s*\d{1,2})\s+(?=[A-ZÀ-Ý][a-zà-ÿ])", re.MULTILINE)
    if len(step.findall(text)) >= 2:
        text = step.sub(r"\1. ", text)
    return renumber(text.strip())


def renumber(text: str) -> str:
    """Étapes numérotées 1, 2, 3… : le modèle continue parfois la liste du tour
    précédent (« 6. », « 7. »), et les garde-fous peuvent retirer une étape."""
    numbered = re.compile(r"^(\s*)(\d{1,2})\.(?=\s)")
    lines, n = [], 0
    for line in text.split("\n"):
        m = numbered.match(line)
        if m:
            n += 1
            line = f"{m.group(1)}{n}." + line[m.end():]
        elif line.strip() and not line.startswith((" ", "\t", "•")):
            n = 0  # une ligne de texte termine la liste : la suivante repart à 1
        lines.append(line)
    text = "\n".join(lines)
    # Espaces de fin de ligne (retours à la ligne Markdown « 2 espaces »)
    text = re.sub(r"[ \t]+$", "", text, flags=re.MULTILINE)
    return text.strip()


def _chat(messages: list[dict], max_tokens: int, temperature: float) -> str:
    payload = {
        "model": settings.llm_model,
        "messages": messages,
        "max_tokens": max_tokens,
        "temperature": temperature,
        "top_p": 0.95,
        "stream": False,
    }
    if settings.llm_no_think:
        # Sans ça, Qwen 3 « réfléchit » des centaines de jetons avant de
        # répondre (17 s au lieu de 1 s pour « 17*3 »), et le juge limité à
        # 5 jetons n'aurait jamais le temps de donner son numéro. Ollama
        # ignore « /no_think » mais respecte reasoning_effort.
        payload["reasoning_effort"] = "none"
    with httpx.Client(timeout=http_timeout(settings.llm_timeout)) as client:
        r = client.post(settings.llm_url, json=payload)
        r.raise_for_status()
        return _strip_thinking(r.json()["choices"][0]["message"].get("content"))


JUDGE_PROMPT = """Tu compares la question d'un utilisateur à des fiches d'une base de
connaissances de support informatique. Une fiche convient seulement si elle traite
EXACTEMENT le même problème (même service, même symptôme). Un problème voisin
(ex. VPN lent au lieu de VPN qui ne se connecte pas, messagerie au lieu d'ENT) ne
convient pas. Réponds uniquement par le numéro de la fiche qui convient, ou 0 si
aucune ne convient."""


def choose_kb_entry(question: str, entries: list[tuple[str, str]]) -> int | None:
    """Demande au LLM laquelle des fiches (question, réponse) répond au
    problème. Retourne l'index (0-based) ou None si aucune ne convient."""
    fiches = "\n\n".join(
        f"Fiche {i}\nQuestion : {q}\nRéponse : {a[:400]}"
        for i, (q, a) in enumerate(entries, 1)
    )
    content = _chat(
        [
            {"role": "system", "content": JUDGE_PROMPT},
            {"role": "user", "content": f"{fiches}\n\nQuestion de l'utilisateur : {question}\n\nNuméro :"},
        ],
        max_tokens=5,
        temperature=0.0,
    )
    m = re.search(r"\d+", content)
    n = int(m.group()) if m else 0
    return n - 1 if 1 <= n <= len(entries) else None


REWRITE_PROMPT = """Tu reçois un échange entre un utilisateur et l'assistant de support
informatique, puis le NOUVEAU message de l'utilisateur. Réécris ce nouveau message
en une question autonome, compréhensible sans l'échange : reprends l'appareil, le
logiciel, le service et le symptôme dont il est question, et ce qui a déjà été
essayé. Si le message parle d'un autre sujet, ne garde que ce nouveau sujet. Si le
message est déjà autonome, recopie-le. Réponds uniquement par la question, en
une phrase."""


def _history_text(history: list[tuple[str, str]], answer_chars: int) -> str:
    return "\n\n".join(
        f"Utilisateur : {q}\nAssistant : {a[:answer_chars]}" for q, a in history
    )


def rewrite_question(history: list[tuple[str, str]], message: str) -> str:
    """« ça ne marche toujours pas » + historique -> question autonome, pour
    chercher dans la KB et sur le web. `history` : [(question, réponse)]."""
    content = _chat(
        [
            {"role": "system", "content": REWRITE_PROMPT},
            {"role": "user", "content": (
                f"Échange :\n{_history_text(history, 300)}\n\n"
                f"Nouveau message : {message}\n\nQuestion autonome :"
            )},
        ],
        max_tokens=120,
        temperature=0.0,
    )
    rewritten = _plain_text(content).splitlines()[0].strip(" «»\"") if content.strip() else ""
    return rewritten or message


def generate(question: str, context: str, history: list[tuple[str, str]] | None = None) -> str:
    """Réponse à partir des extraits web. `history` : tours précédents
    [(question, réponse)], pour ne pas reproposer ce qui n'a pas marché."""
    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    for q, a in history or []:
        messages.append({"role": "user", "content": q})
        messages.append({"role": "assistant", "content": a[:HISTORY_ANSWER_CHARS]})
    retry = (
        "\n\nVos réponses précédentes n'ont pas résolu le problème : ne répétez "
        "aucune de leurs étapes. Proposez uniquement des pistes nouvelles ; s'il n'y "
        "en a pas, dites-le et conseillez de cliquer sur « Non, contacter un "
        "technicien »."
    ) if history else ""
    messages.append({"role": "user", "content": (
        f"Contexte (extraits web) :\n{context}\n\n"
        f"Question de l'utilisateur :\n{question}{retry}"
    )})
    content = _chat(messages, max_tokens=600, temperature=0.2)
    answer, fixes = safety.apply(_plain_text(content))
    if fixes:
        log.warning("Garde-fous appliqués à la réponse : %s", " | ".join(fixes))
    return renumber(answer)
