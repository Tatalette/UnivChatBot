"""Évalue la correspondance question -> fiche de la KB (seuil + juge LLM).

À lancer sur la base de démo (scripts/seed_kb.py) :
    docker compose exec -T chatbot python - < scripts/eval_kb.py

Chaque cas indique la fiche attendue (sa question exacte) ou None quand la
question doit partir sur le web (problème voisin mais différent).
"""
import time

from chatbot.db.session import SessionLocal
from chatbot.services import pipeline

VPN = "Mon VPN ne se connecte pas"
ENT = "Comment changer mon mot de passe ENT ?"
PRINT = "Imprimante du bâtiment Desanti ne fonctionne pas"
WIFI = "Comment accéder au WiFi Eduroam ?"
RESET = "Réinitialiser mon mot de passe universitaire"

CASES = [
    # Reformulations : la fiche doit être trouvée
    ("impossible de me connecter au vpn depuis chez moi", VPN),
    ("Je voudrais modifier le mot de passe de mon ENT", ENT),
    ("l'imprimante de Desanti n'imprime plus rien", PRINT),
    ("Je n'arrive pas à me connecter à eduroam sur Windows 11", WIFI),
    ("J'ai oublié mon mot de passe de l'université", RESET),
    ("comment se connecter au wifi de la fac", WIFI),
    # Problèmes voisins : aucune fiche ne convient
    ("Le VPN est très lent quand je suis connecté", None),
    ("Ma boîte mail universitaire est pleine", None),
    ("Comment installer une imprimante sur mon Mac personnel ?", None),
    ("Teams ne se lance pas sur Ubuntu", None),
]


def main() -> None:
    ok = 0
    db = SessionLocal()
    try:
        for question, expected in CASES:
            t = time.time()
            candidates, _ = pipeline._search_kb(db, question)
            chosen = pipeline._match_kb(question, candidates)
            got = chosen.question if chosen else None
            score = candidates[0][1] if candidates else 0.0
            good = got == expected
            ok += good
            print(f"{'OK ' if good else 'ERR'} {time.time() - t:4.1f}s  score {score:.2f}  "
                  f"{question!r} -> {got!r}" + ("" if good else f" (attendu {expected!r})"))
    finally:
        db.close()
    print(f"\n{ok}/{len(CASES)} correct(s)")


main()
