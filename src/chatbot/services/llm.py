import re

import httpx

from chatbot.config import http_timeout, settings

SYSTEM_PROMPT = """Tu es TARS, l'assistant de support informatique de l'Université de Corse.
Tu aides les étudiants et le personnel à résoudre leurs problèmes techniques
(connexion, Wi-Fi, ENT, messagerie, impression, logiciels, matériel...).

Règles :
- Réponds en français, de manière concise, avec des étapes numérotées si c'est une procédure.
- Appuie-toi en priorité sur les extraits web fournis dans le contexte.
- Si le contexte est insuffisant, tu peux donner des vérifications génériques et sûres,
  mais n'invente jamais d'adresse, de nom de service ou de procédure propre à l'université.
- Si tu ne sais pas, dis-le clairement et conseille de contacter un technicien.
- Ne demande jamais de mot de passe.
- Écris en texte brut : pas de Markdown (ni **gras**, ni titres #)."""


def _plain_text(text: str) -> str:
    """Retire le Markdown que le modèle produit malgré la consigne
    (la bulle du chat affiche du texte brut)."""
    text = re.sub(r"\*\*(.+?)\*\*", r"\1", text)
    text = re.sub(r"__(.+?)__", r"\1", text)
    text = re.sub(r"^#{1,6}\s*", "", text, flags=re.MULTILINE)
    text = re.sub(r"^(\s*)[*-]\s+", r"\1• ", text, flags=re.MULTILINE)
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
    with httpx.Client(timeout=http_timeout(settings.llm_timeout)) as client:
        r = client.post(settings.llm_url, json=payload)
        r.raise_for_status()
        return r.json()["choices"][0]["message"]["content"]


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


def generate(question: str, context: str) -> str:
    user_msg = (
        f"Contexte (extraits web) :\n{context}\n\n"
        f"Question de l'utilisateur :\n{question}"
    )
    content = _chat(
        [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_msg},
        ],
        max_tokens=1000,
        temperature=0.2,
    )
    return _plain_text(content)
