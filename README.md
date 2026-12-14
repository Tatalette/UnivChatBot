# Chatbot de support informatique – Université de Corse

Chatbot intégré à GLPI qui répond aux problèmes techniques des utilisateurs
(déjà authentifiés dans GLPI).

1. La question est d'abord cherchée dans la **base de connaissances** du chatbot
   (réponses validées par un technicien).
2. Sinon, le chatbot **cherche sur Internet**, classe les résultats (reranker) et
   fait rédiger une réponse par le LLM de l'université (**gemma3-4b-it**).
3. L'utilisateur **valide ou refuse** chaque réponse :
   - refus → un **ticket GLPI** est ouvert à son nom, un technicien s'en occupe ;
   - une **nouvelle** réponse (web + LLM), acceptée ou refusée, part en
     **relecture technicien** : elle n'entre dans la base de connaissances que si
     un technicien la valide (éventuellement après correction).
4. Quand un technicien **résout un ticket** ouvert par le chatbot, sa solution
   part aussi en relecture : le chatbot **apprend des techniciens**.
5. La discussion peut continuer (« ça ne marche toujours pas ») : le chatbot
   tient compte des échanges précédents et ne repropose pas ce qui a échoué ;
   un ticket ouvert en cours de discussion contient tout l'historique.

Détails : [docs/architecture.md](docs/architecture.md) · API : [docs/api.md](docs/api.md) · Sécurité : [docs/securite.md](docs/securite.md)

> **Branche `main`** : l'IA est servie par les serveurs de l'université (VPN requis).
> La branche `LLMLocal` fait tourner toute l'IA en local avec Ollama, sans VPN.
> La configuration de l'IA est dans `ia.env`, propre à chaque branche :
> voir [Changer de branche](#changer-de-branche).

## Prérequis

- Docker + Docker Compose
- **VPN de l'Université de Corse connecté** (les modèles d'IA ne répondent pas sans) :
  ```bash
  ./scripts/vpn-connect.sh
  ```

### Modèles utilisés (serveurs de l'université)

| Rôle        | Modèle                          | Remarque                          |
|-------------|---------------------------------|-----------------------------------|
| LLM         | `google/gemma3-4b-it`           | API compatible OpenAI             |
| Embeddings  | `BAAI/bge-multilingual-gemma2`  | 3584 dimensions                   |
| Reranking   | `BAAI/bge-reranker-v2-gemma`    | classe les passages des pages web |

Les adresses sont dans `ia.env`. Le conteneur `chatbot` joint ces serveurs
par la route de la machine hôte : rien à configurer dans Docker, il suffit que
le VPN soit connecté. `curl -s localhost:8000/health` affiche
`timeout (VPN connecté ?)` sinon.

### Changer de modèle d'embeddings

La dimension des vecteurs dépend du modèle (`EMBEDDINGS_DIM` dans `ia.env`). L'API adapte
la table au démarrage si la base de connaissances est vide ; sinon elle refuse
de démarrer (les vecteurs existants seraient incompatibles).

### Changer de branche

Les réglages de l'IA (URL, modèles, dimension des embeddings, seuils KB,
délai du LLM) sont dans **`ia.env`**, versionné et différent sur chaque branche.
`.env` ne contient que les secrets et les réglages communs : il ne change pas.
Chaque branche a aussi sa propre base PostgreSQL (`pgdata` sur LLMLocal,
`pgdata-univ` sur `main`) : les vecteurs de 1024 et 3584 dimensions ne se mélangent pas.
GLPI est partagé.

```bash
# IA de l'université (VPN connecté sur la machine)
git checkout main
docker compose up -d --build --remove-orphans   # arrête aussi Ollama

# IA locale
git checkout LLMLocal
docker compose up -d --build
./scripts/demo_prepare.sh                       # précharge les modèles
```

## Installation

```bash
cp .env.example .env
# Dans .env, remplacer les « changeme » AVANT le premier démarrage :
#   CHATBOT_API_KEY  (python -c "import secrets; print(secrets.token_urlsafe(32))")
#   POSTGRES_PASSWORD, GLPI_DB_PASSWORD, GLPI_DB_ROOT_PASSWORD
docker compose up -d --build
```

L'API refuse de démarrer sans `CHATBOT_API_KEY` (16 caractères minimum) :
c'est la clé que le plugin GLPI envoie à chaque appel. Voir [docs/securite.md](docs/securite.md).

### 1. Installer GLPI (première fois)

Ouvrir http://localhost:8080 et suivre l'assistant :
serveur SQL `glpi-db`, utilisateur `glpi`, mot de passe = `GLPI_DB_PASSWORD`, base `glpidb`.
Comptes par défaut : `glpi/glpi` (super-admin), `tech/tech`, `normal/normal`, `post-only/post-only`.

> GLPI est figé en **10.0.28** dans `docker-compose.yml` : le plugin cible GLPI 10.0.

### 2. Activer le plugin

*Configuration > Plugins* → « Chatbot IA » → **Installer** puis **Activer**
(ou en console :)

```bash
docker exec -u www-data glpi php bin/console glpi:plugin:install chatbot --username=glpi
docker exec -u www-data glpi php bin/console glpi:plugin:activate chatbot
```

- Utilisateurs (interface simplifiée) : menu **Chatbot IA**
- Interface standard : *Assistance > Chatbot IA*
- Techniciens (droit de modifier les tickets) :
  - *Assistance > Relecture chatbot* : valider / corriger / écarter les réponses,
    y compris les solutions saisies dans les tickets ouverts par le chatbot ;
  - *Assistance > Base du chatbot* : rechercher, corriger, supprimer les fiches,
    importer la FAQ GLPI ;
  - *Assistance > Statistiques chatbot* : tableau de bord (questions par jour,
    taux de résolution, fiches les plus utiles, temps de réponse, derniers refus).

### 3. Activer l'API REST de GLPI

*Configuration > Générale > API* :
- Activer l'API REST : Oui · Connexion avec identifiants : Oui · Connexion avec jeton externe : Oui
- *Ajouter un client de l'API* : nom `POC-IA`, actif, **générer un App Token**.
  Mettre la plage IPv4 à vide (ou celle du réseau Docker).

*Administration > Utilisateurs > glpi > Jeton d'API* → **Régénérer**.

Reporter les deux jetons dans `.env` (`GLPI_APP_TOKEN`, `GLPI_USER_TOKEN`) puis :

```bash
docker compose up -d chatbot   # recharge le .env
```

### 4. Amorcer la base de connaissances (optionnel)

```bash
docker compose exec -T chatbot python - < scripts/seed_kb.py
```

> Les Q/R de `seed_kb.py` sont des **exemples de démonstration** : à remplacer par
> de vraies procédures de l'université.

Pour reprendre la **base de connaissances de GLPI** : page *Assistance > Base du
chatbot*, bouton **Importer la FAQ GLPI**. Chaque article publié dans la FAQ
devient une fiche (les articles hors FAQ, souvent internes aux techniciens, sont
ignorés). Relancer l'import reporte les modifications et suppressions faites
dans GLPI ; une fiche corrigée dans le chatbot est conservée tant que l'article
GLPI ne change pas.

## Vérifications

```bash
curl -s localhost:8000/health | jq      # tout doit être "ok" (sinon : VPN connecté ?)
```

Évaluation complète (25 questions : bonnes fiches, problèmes voisins qui
doivent partir sur le web, politesses, suites de discussion ; temps de réponse
et contrôles de sécurité des réponses de l'IA). Résultat dans
[docs/evaluation.md](docs/evaluation.md), notation manuelle dans
`docs/evaluation_notation.csv` :

```bash
docker compose run --rm -v ./scripts:/app/scripts -v ./docs:/app/docs chatbot python scripts/eval.py
```

Démonstration : [docs/demo.md](docs/demo.md), préparation avec `./scripts/demo_prepare.sh`.

Qualité de la correspondance avec la KB seule (10 questions, plus rapide) :

```bash
docker compose exec -T chatbot python - < scripts/eval_kb.py
```

Les seuils `SIMILARITY_THRESHOLD` / `KB_CANDIDATE_THRESHOLD` ont été réglés
avec bge-m3 (branche LLMLocal : 9/10 avec qwen3:8b comme juge) : relancer ce
script après un changement de modèle d'embeddings et les ajuster si besoin.

## Tests

Les tests utilisent PostgreSQL (pgvector) et annulent leurs écritures :

```bash
docker compose run --rm -v ./tests:/app/tests -w /app chatbot python -m pytest -q tests
```

## Structure

```
src/chatbot/          API FastAPI (pipeline, KB, relecture, tickets GLPI)
plugins_glpi/chatbot/ plugin GLPI (chat, relecture, base, statistiques, appels AJAX)
scripts/              seed de la KB, évaluation, préparation de la démo, connexion VPN (branche main)
tests/                tests pytest
ia.env                configuration de l'IA de la branche (versionnée, sans secret)
.env.example          modèle de .env : secrets et réglages communs
```
