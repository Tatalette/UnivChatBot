# Chatbot de support informatique – Université de Corse

Chatbot intégré à GLPI qui répond aux problèmes techniques des utilisateurs
(déjà authentifiés dans GLPI).

1. La question est d'abord cherchée dans la **base de connaissances** du chatbot
   (réponses validées par un technicien).
2. Sinon, le chatbot **cherche sur Internet**, classe les résultats et fait rédiger
   une réponse par un **LLM local** (**gemma3:12b** servi par Ollama).
3. L'utilisateur **valide ou refuse** chaque réponse :
   - refus → un **ticket GLPI** est ouvert à son nom, un technicien s'en occupe ;
   - une **nouvelle** réponse (web + LLM), acceptée ou refusée, part en
     **relecture technicien** : elle n'entre dans la base de connaissances que si
     un technicien la valide (éventuellement après correction).
4. Quand un technicien **résout un ticket** ouvert par le chatbot, sa solution
   part aussi en relecture : le chatbot **apprend des techniciens**.

Détails : [docs/architecture.md](docs/architecture.md) · API : [docs/api.md](docs/api.md)

> **Branche `LLMLocal`** : toute l'IA tourne en local avec Ollama, sans VPN.
> La branche `main` utilise les serveurs d'IA de l'université (VPN requis) ;
> on peut y revenir via la section « Alternative » de `.env.example`.

## Prérequis

- Docker + Docker Compose
- ~12 Go de disque pour les modèles, 16 Go de RAM conseillés
- Optionnel mais fortement conseillé : GPU NVIDIA (voir plus bas)

### Modèles utilisés

| Rôle        | Modèle Ollama  | Taille | Remarque                                   |
|-------------|----------------|--------|--------------------------------------------|
| LLM         | `gemma3:12b`   | 8,1 Go | `gemma3:4b` (3,3 Go) bien plus rapide      |
| Embeddings  | `bge-m3`       | 1,2 Go | multilingue, 1024 dimensions               |
| Reranking   | –              | –      | similarité d'embeddings (pas de reranker Ollama) |

Les modèles sont téléchargés automatiquement au premier `docker compose up`
(service `ollama-init`, suivre avec `docker compose logs -f ollama-init`).

### GPU NVIDIA

Sans GPU, gemma3:12b tourne sur CPU (lent : plusieurs minutes par réponse).
Pour donner le GPU à Ollama (exemple Arch Linux) :

```bash
sudo pacman -S nvidia-container-toolkit
sudo nvidia-ctk runtime configure --runtime=docker
sudo systemctl restart docker
```

puis décommenter `COMPOSE_FILE=docker-compose.yml:docker-compose.gpu.yml` dans `.env`
et relancer `docker compose up -d`. Avec 6 Go de VRAM, gemma3:12b est réparti
entre GPU et CPU ; `gemma3:4b` tient entièrement en VRAM.

### Changer de modèle d'embeddings

La dimension des vecteurs dépend du modèle (`EMBEDDINGS_DIM`). L'API adapte
la table au démarrage si la base de connaissances est vide ; sinon elle refuse
de démarrer (les vecteurs existants seraient incompatibles).

## Installation

```bash
cp .env.example .env
docker compose up -d --build
```

### 1. Installer GLPI (première fois)

Ouvrir http://localhost:8080 et suivre l'assistant :
serveur SQL `glpi-db`, utilisateur `glpi`, mot de passe `glpipass`, base `glpidb`.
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
  - *Assistance > Base du chatbot* : rechercher, corriger, supprimer les fiches.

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

## Vérifications

```bash
curl -s localhost:8000/health | jq      # tout doit être "ok" (ollama_models compris)
./scripts/smoke_test.sh                 # scénario complet (nécessite jq)
```

## Tests

Les tests utilisent PostgreSQL (pgvector) et annulent leurs écritures :

```bash
docker compose run --rm -v ./tests:/app/tests -w /app chatbot python -m pytest -q tests
```

## Structure

```
src/chatbot/          API FastAPI (pipeline, KB, relecture, tickets GLPI)
plugins_glpi/chatbot/ plugin GLPI (pages chat + relecture, appels AJAX)
scripts/              seed de la KB, smoke test, connexion VPN
tests/                tests pytest
```
