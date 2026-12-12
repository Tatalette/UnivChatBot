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
- Ne demande jamais de mot de passe."""


def generate(question: str, context: str) -> str:
    user_msg = (
        f"Contexte (extraits web) :\n{context}\n\n"
        f"Question de l'utilisateur :\n{question}"
    )
    payload = {
        "model": settings.llm_model,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_msg},
        ],
        "max_tokens": 1000,
        "temperature": 0.2,
        "top_p": 0.95,
        "stream": False,
    }
    with httpx.Client(timeout=http_timeout(settings.llm_timeout)) as client:
        r = client.post(settings.llm_url, json=payload)
        r.raise_for_status()
        data = r.json()
    return data["choices"][0]["message"]["content"].strip()
