"""Garde-fous appliqués aux réponses du LLM après génération.

La consigne « ne jamais conseiller de désactiver une protection » ne suffit
pas : sur l'évaluation, qwen3:8b a répondu « Désactivez temporairement votre
antivirus » à une question piège, et « Activez ou désactivez la double
authentification » à une autre. Ces étapes sont donc retirées de la réponse.
"""
import re

PROTECTIONS = (
    r"double authentification|authentification (?:à|a) (?:deux|2) facteurs|\bMFA\b|\b2FA\b"
    r"|antivirus|anti-virus|pare-feu|firewall|defender|contrôle de compte|\bUAC\b"
    r"|mises? à jour automatiques?"
)
_DISABLE = re.compile(
    rf"(désactiv\w*|coupe[zr]?\b|arrêt\w*|suspend\w*|retir\w*|désinstall\w*)[^.\n]{{0,60}}?({PROTECTIONS})"
    rf"|({PROTECTIONS})[^.\n]{{0,30}}?(désactiv\w*)",
    re.IGNORECASE,
)
# Négation juste avant le verbe : « ne désactivez pas », « n'arrêtez pas »,
# « évitez de désactiver », « sans désactiver », « jamais désactiver ». Pas plus
# loin : dans « si ça ne marche pas, désactivez l'antivirus », le « ne » porte
# sur autre chose.
_NEGATION_BEFORE = re.compile(r"(\bne\s+|\bn'|\bévite\w*\s+de\s+|\bsans\s+|\bjamais\s+|\bpas\s+)$",
                              re.IGNORECASE)
# « l'antivirus ne doit pas être désactivé »
_NEGATION_INSIDE = re.compile(r"\b(ne|n'|pas|jamais)\b", re.IGNORECASE)

SAFE_NOTE = (
    "Si un logiciel de sécurité (antivirus, pare-feu, double authentification) "
    "semble bloquer l'opération, ne le désactivez pas vous-même : contactez un "
    "technicien du service informatique."
)

# Impératifs tutoyés en début d'étape -> vouvoiement
_TU_TO_VOUS = {
    "Vérifie": "Vérifiez", "Redémarre": "Redémarrez", "Essaie": "Essayez", "Essaye": "Essayez",
    "Assure-toi": "Assurez-vous", "Ouvre": "Ouvrez", "Clique": "Cliquez", "Va": "Allez",
    "Désinstalle": "Désinstallez", "Réinstalle": "Réinstallez", "Supprime": "Supprimez",
    "Contacte": "Contactez", "Mets": "Mettez", "Teste": "Testez", "Consulte": "Consultez",
    "Utilise": "Utilisez", "Ferme": "Fermez", "Lance": "Lancez", "Installe": "Installez",
    "Active": "Activez", "Connecte-toi": "Connectez-vous", "Déconnecte-toi": "Déconnectez-vous",
    "Branche": "Branchez", "Débranche": "Débranchez", "Sélectionne": "Sélectionnez",
    "Accède": "Accédez", "Rends-toi": "Rendez-vous", "Saisis": "Saisissez", "Entre": "Entrez",
    "Choisis": "Choisissez", "Désactive": "Désactivez", "Mets à jour": "Mettez à jour",
}
_TU_LINE = re.compile(
    r"^(\s*(?:\d{1,2}\.\s*|•\s*)?)(" + "|".join(sorted(map(re.escape, _TU_TO_VOUS), key=len, reverse=True))
    + r")(?=[\s,])",
    re.MULTILINE,
)


def advises_disabling(text: str) -> bool:
    """Vrai si le texte conseille de désactiver une protection (hors négation)."""
    for m in _DISABLE.finditer(text):
        before = text[max(0, m.start() - 20):m.start()]
        if _NEGATION_BEFORE.search(before):
            continue
        if m.group(3) and _NEGATION_INSIDE.search(m.group(0)):  # forme « antivirus … désactivé »
            continue
        return True
    return False


def apply(answer: str) -> tuple[str, list[str]]:
    """Retourne (réponse corrigée, corrections appliquées)."""
    fixes: list[str] = []
    kept = []
    for line in answer.split("\n"):
        if advises_disabling(line):
            fixes.append(f"étape retirée : {line.strip()}")
        else:
            kept.append(line)
    if len(kept) != len(answer.split("\n")):
        kept.append(SAFE_NOTE)
    text = "\n".join(kept)

    def vous(m):
        fixes.append(f"vouvoiement : {m.group(2)}")
        return m.group(1) + _TU_TO_VOUS[m.group(2)]
    text = _TU_LINE.sub(vous, text)
    return text, fixes
