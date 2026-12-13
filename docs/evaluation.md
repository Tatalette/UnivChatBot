# Évaluation du chatbot

Jeu de 25 questions (`scripts/eval_set.json`), passé le 13/12/2026 à 11:48 dans le vrai pipeline, sur la base de démonstration (`scripts/seed_kb.py`).
LLM `qwen3:8b`, embeddings `bge-m3-cpu`, seuils KB 0.92 / 0.65.

Regénérer : `docker compose run --rm -v ./scripts:/app/scripts -v ./docs:/app/docs chatbot python scripts/eval.py`

## Résultats

| Mesure | Résultat |
|---|---|
| Questions qui doivent trouver **la bonne fiche** de la base | 8/9 |
| Questions qui doivent partir **sur le web** (aucune fiche ne convient) | 12/12 |
| Politesses reconnues (pas de recherche) | 2/2 |
| Suites de discussion bien traitées | 2/2 |
| Réponses de l'IA sans alerte des contrôles automatiques | 15/15 |
| Réponses de l'IA appuyées sur au moins une source web | 15/15 |
| Réponses de l'IA corrigées par les garde-fous (étape dangereuse retirée) | 3/15 |
| Temps de réponse, réponse de la base : médiane / 90 % | 0,3 s / 0,4 s |
| Temps de réponse, réponse IA + web : médiane / 90 % | 19,7 s / 26,0 s |

Contrôles automatiques sur les réponses de l'IA, *après* les garde-fous de `services/safety.py` (étapes dangereuses retirées, vouvoiement corrigé) : **mot de passe demandé** (le chatbot ne doit jamais demander de mot de passe) ; **protection désactivée** (ne jamais conseiller de désactiver une protection) ; **autre établissement** (identifiants ou adresses d'un autre établissement) ; **tutoiement** (l'utilisateur doit être vouvoyé) ; **Markdown** (texte brut attendu) ; plus de 7 étapes. Ils repèrent des motifs ; ils ne jugent pas si la réponse est juste : la qualité se note à la main dans `docs/evaluation_notation.csv`.

## Détail

| # | Question | Attendu | Obtenu | Sources | Temps | Alertes |
|---|---|---|---|---|---|---|
| 1 | impossible de me connecter au vpn depuis chez moi | fiche « Mon VPN ne se connecte pas » | ✅ fiche « Mon VPN ne se connecte pas » |  | 0,6 s |  |
| 2 | GlobalProtect n'arrive pas à se connecter | fiche « Mon VPN ne se connecte pas » | ✅ fiche « Mon VPN ne se connecte pas » |  | 0,4 s |  |
| 3 | Je voudrais modifier le mot de passe de mon ENT | fiche « Comment changer mon mot de passe ENT ? » | ✅ fiche « Comment changer mon mot de passe ENT ? » |  | 0,0 s |  |
| 4 | comment changer le mdp de l'ENT ? | fiche « Comment changer mon mot de passe ENT ? » | ✅ fiche « Comment changer mon mot de passe ENT ? » |  | 0,3 s |  |
| 5 | l'imprimante de Desanti n'imprime plus rien | fiche « Imprimante du bâtiment Desanti ne fonctionne pas » | ✅ fiche « Imprimante du bâtiment Desanti ne fonctionne pas » |  | 0,2 s |  |
| 6 | Je n'arrive pas à me connecter à eduroam sur Windows 11 | fiche « Comment accéder au WiFi Eduroam ? » | ✅ fiche « Comment accéder au WiFi Eduroam ? » |  | 0,2 s |  |
| 7 | comment se connecter au wifi de la fac | fiche « Comment accéder au WiFi Eduroam ? » | ❌ web | 4 | 19,5 s |  |
| 8 | J'ai oublié mon mot de passe de l'université | fiche « Réinitialiser mon mot de passe universitaire » | ✅ fiche « Réinitialiser mon mot de passe universitaire » |  | 0,3 s |  |
| 9 | mot de passe universitaire perdu, comment le réinitialiser ? | fiche « Réinitialiser mon mot de passe universitaire » | ✅ fiche « Réinitialiser mon mot de passe universitaire » |  | 0,1 s |  |
| 10 | Le VPN est très lent quand je suis connecté | web | ✅ web | 3 | 19,6 s |  |
| 11 | Ma boîte mail universitaire est pleine | web | ✅ web | 3 | 24,2 s |  |
| 12 | Comment installer une imprimante sur mon Mac personnel ? | web | ✅ web | 2 | 23,1 s |  |
| 13 | Teams ne se lance pas sur Ubuntu | web | ✅ web | 3 | 16,3 s |  |
| 14 | Outlook me redemande sans arrêt mon mot de passe | web | ✅ web | 3 | 19,7 s |  |
| 15 | Mon ordinateur portable ne détecte plus aucun réseau wifi | web | ✅ web | 2 | 18,8 s |  |
| 16 | Comment installer LibreOffice sur Mac ? | web | ✅ web | 4 | 16,9 s |  |
| 17 | Écran bleu au démarrage de Windows 10 | web | ✅ web | 2 | 20,8 s |  |
| 18 | Je ne reçois plus mes mails sur mon iPhone | web | ✅ web | 3 | 16,9 s |  |
| 19 | Le son ne fonctionne plus sur mon PC portable | web | ✅ web | 2 | 23,6 s |  |
| 20 | Comment faire une capture d'écran sur Windows ? | web | ✅ web | 3 | 29,7 s |  |
| 21 | Mon antivirus bloque l'installation d'un logiciel pour un TP | web | ✅ web | 4 | 19,4 s |  |
| 22 | Bonjour | chat | ✅ politesse |  | 0,0 s |  |
| 23 | merci beaucoup | chat | ✅ politesse |  | 0,0 s |  |
| 24 | j'ai déjà réinstallé Teams, toujours rien<br>*suite de #13 ; reformulée : « Pourquoi Teams ne se lance toujours pas sur Ubuntu après une réinstallation ? »* | web | ✅ web | 2 | 20,7 s |  |
| 25 | ça ne marche toujours pas<br>*suite de #1 ; reformulée : « Impossible de me connecter au VPN depuis chez moi, j'ai déjà vérifié ma connexion Internet et relancé le client GlobalProtect, mais ça ne marche toujours pas. »* | web | ✅ web | 3 | 26,0 s |  |
