# Chatbot de support informatique – Université de Corse

Chatbot intégré à GLPI qui répond aux problèmes techniques des utilisateurs
(déjà authentifiés dans GLPI).

1. La question est d'abord cherchée dans la **base de connaissances** du chatbot
   (réponses validées par un technicien).
2. Sinon, le chatbot **cherche sur Internet**, classe les résultats et fait rédiger
   une réponse par un **LLM local** (**qwen3:8b** servi par Ollama).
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

> **Branche `LLMLocal`** : toute l'IA tourne en local avec Ollama, sans VPN.
> La branche `main` utilise les serveurs d'IA de l'université (VPN requis).
> La configuration de l'IA est dans `ia.env`, propre à chaque branche :
> voir [Changer de branche](#changer-de-branche).

## Prérequis

- Docker + Docker Compose
- ~12 Go de disque pour les modèles, 16 Go de RAM conseillés
- Optionnel mais fortement conseillé : GPU NVIDIA (voir plus bas)

### Modèles utilisés

| Rôle        | Modèle Ollama  | Taille | Remarque                                   |
|-------------|----------------|--------|--------------------------------------------|
| LLM         | `qwen3:8b`     | 5,2 Go | mode « réflexion » désactivé (plus rapide) |
| Embeddings  | `bge-m3-cpu`   | 1,2 Go | bge-m3 (multilingue, 1024 dim.) forcé sur CPU |
| Reranking   | –              | –      | similarité d'embeddings (pas de reranker Ollama) |

Les modèles sont téléchargés automatiquement au premier `docker compose up`
(service `ollama-init`, suivre avec `docker compose logs -f ollama-init`).
Un nom terminé par `-cpu` désigne une variante créée localement, forcée sur le
processeur (`num_gpu 0`) : avec 6 Go de VRAM, le LLM et bge-m3 ne tiennent pas
ensemble sur le GPU, et Ollama déchargeait l'un pour charger l'autre à chaque
question (8 à 10 s perdues). Sur CPU, bge-m3 encode une question en 0,03 s.

### GPU NVIDIA

Sans GPU, le LLM tourne sur CPU (lent : une à plusieurs minutes par réponse).
Pour donner le GPU à Ollama (exemple Arch Linux) :

```bash
sudo pacman -S nvidia-container-toolkit
sudo nvidia-ctk runtime configure --runtime=docker
sudo systemctl restart docker
```

puis décommenter `COMPOSE_FILE=docker-compose.yml:docker-compose.gpu.yml` dans `.env`
et relancer `docker compose up -d`. Avec 6 Go de VRAM, qwen3:8b tient presque
entièrement sur le GPU. `gemma3:12b` (8,1 Go) a été essayé : réparti à moitié
sur le CPU, il saturait un portable de 16 Go de RAM (réponses de 1 à 3 min).

Temps mesurés (RTX 4050 6 Go, 16 Go de RAM) pour une question qui part sur le
web : 22 à 29 s au total, dont recherche 5 s, lecture des pages 1 à 4 s,
classement des passages 6 s, LLM 10 à 13 s. Une réponse de la KB : moins de 1 s.
Le détail apparaît dans `docker compose logs chatbot` (lignes `KB :`, `Web :`, `LLM :`).

### Changer de modèle d'embeddings

La dimension des vecteurs dépend du modèle (`EMBEDDINGS_DIM` dans `ia.env`). L'API adapte
la table au démarrage si la base de connaissances est vide ; sinon elle refuse
de démarrer (les vecteurs existants seraient incompatibles).

### Changer de branche

Les réglages de l'IA (URL, modèles, dimension des embeddings, seuils KB,
délai du LLM) sont dans **`ia.env`**, versionné et différent sur chaque branche.
`.env` ne contient que les secrets et les réglages communs : il ne change pas.
Chaque branche a aussi sa propre base PostgreSQL (`pgdata` ici, `pgdata-univ`
sur `main`) : les vecteurs de 1024 et 3584 dimensions ne se mélangent pas.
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
curl -s localhost:8000/health | jq   # tout doit être "ok" (ollama_models compris)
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

Résultat avec qwen3:8b comme juge : 9/10, moins de 0,5 s par question (seule
« wifi de la fac » n'est pas rapprochée de la fiche Eduroam).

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
