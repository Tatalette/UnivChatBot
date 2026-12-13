"""Messages qui ne décrivent pas un problème (« Bonjour », « merci », « ok ») :
réponse immédiate, sans recherche web ni LLM, et rien n'est enregistré.
Sans ça, « Bonjour » partait sur le web (page Wikipédia « Bonjour ») et
produisait sept étapes de dépannage génériques."""
import re
import unicodedata

_GREETING = {"bonjour", "bonsoir", "salut", "hello", "coucou", "hey", "bjr", "slt"}
_THANKS = {"merci", "thanks", "remercie"}
_BYE = {"revoir", "bye", "ciao"}
_ACK = {"ok", "okay", "oui", "non", "accord", "super", "parfait", "cool", "top",
        "genial", "nickel", "bien", "tres", "beaucoup", "bonne", "journee",
        "soiree", "au", "d", "je", "vous", "a", "tous", "madame", "monsieur",
        "tars", "cordialement", "ca", "marche"}
# Tous les mots du message doivent être dans ce vocabulaire : « ça marche » est
# un accord, « ça marche pas » ou « bonjour, mon wifi… » sont de vraies questions.
_VOCAB = _GREETING | _THANKS | _BYE | _ACK

GREETING_REPLY = (
    "Bonjour ! Je suis l'assistant informatique de l'Université de Corse. "
    "Décrivez votre problème (appareil, logiciel ou service concerné, message "
    "d'erreur éventuel) et je vous propose une solution."
)
THANKS_REPLY = (
    "Avec plaisir ! Si la réponse a résolu votre problème, cliquez sur « Oui » "
    "sous la réponse ; sinon, décrivez ce qui ne fonctionne pas."
)
BYE_REPLY = "Au revoir, bonne journée !"
VAGUE_REPLY = (
    "Pour indiquer si la réponse vous a aidé, utilisez les boutons sous la "
    "réponse. Sinon, décrivez votre problème plus en détail."
)


def _words(text: str) -> list[str]:
    text = unicodedata.normalize("NFKD", text.lower())
    text = "".join(c for c in text if not unicodedata.combining(c))
    return re.findall(r"[a-z]+", text)


def reply(message: str) -> str | None:
    """Réponse toute faite si le message n'est que politesse, sinon None."""
    words = _words(message)
    if not words or len(words) > 8 or not set(words) <= _VOCAB:
        return None
    if set(words) & _GREETING:
        return GREETING_REPLY
    if set(words) & _THANKS:
        return THANKS_REPLY
    if set(words) & _BYE:
        return BYE_REPLY
    return VAGUE_REPLY
