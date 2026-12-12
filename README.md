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

Détails : [docs/architecture.md](docs/architecture.md) · API : [docs/api.md](docs/api.md)

## Prérequis

- Docker + Docker Compose
- **VPN de l'Université de Corse connecté** (les modèles d'IA ne répondent pas sans) :
  ```bash
  sudo -E gpclient connect vpn.univ-corse.fr
  ```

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

*Configuration > Plugins* → « Chatbot IA » → **Installer** puis **Activer**.

- Utilisateurs (interface simplifiée) : menu **Chatbot IA**
- Interface standard : *Assistance > Chatbot IA*
- Techniciens : *Assistance > Relecture chatbot*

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
curl -s localhost:8000/health | jq      # tout doit être "ok"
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
