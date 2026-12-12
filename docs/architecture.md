# Architecture

```
Navigateur ──► GLPI 10 (plugin chatbot) ──► API FastAPI ──► PostgreSQL + pgvector
   (session GLPI,     │   ajax/*.php          │              (KB + conversations)
    jeton CSRF)       │                       ├──► IA université (VPN) :
                      │                       │      embeddings  bge-multilingual-gemma2
                      │                       │      reranker    bge-reranker-v2-gemma
                      │                       │      LLM         gemma3-4b-it
                      │                       ├──► Recherche web (ddgs)
                      ◄── API REST GLPI ◄─────┘    (création des tickets)
```

## Conteneurs (`docker-compose.yml`)

| Service    | Rôle                                   | Port  |
|------------|----------------------------------------|-------|
| `glpi`     | GLPI 10.0.28 + plugin monté en lecture | 8080  |
| `glpi-db`  | MariaDB de GLPI                         | –     |
| `postgres` | pgvector : KB et conversations          | –     |
| `ollama`   | LLM + embeddings en local               | –     |
| `ollama-init` | télécharge les modèles puis s'arrête | –     |
| `chatbot`  | API FastAPI                             | 8000  |

## Cycle de vie d'une question

```
/ask ──► KB : similarité cosinus de la meilleure fiche
          ├─ ≥ SIMILARITY_THRESHOLD (0,92)          : réponse "kb"
          ├─ ≥ KB_CANDIDATE_THRESHOLD (0,65)        : le LLM vérifie qu'une des
          │    3 meilleures fiches traite le MÊME problème → "kb" ou web
          └─ sinon : web ► rerank ► LLM : réponse "web+llm"
                                   │
          conversation.status = proposed
                 │
     ┌───────────┴────────────┐
 /validate                 /reject
 status = accepted         status = rejected + ticket GLPI (demandeur = utilisateur)
     │                         │
     │                         └─► le technicien traite le ticket et ajoute
     │                             une solution dans GLPI
     │                                  │ hook item_add (ITILSolution)
     │                                  ▼
     │                         POST /tickets/{id}/solution
     │                                  │
     └── si web+llm ──► review_status = pending ◄──┘
                       │
          technicien (page « Relecture chatbot »)
           ├─ approve : nouvelle fiche, ou remplacement d'une fiche existante
           │            (+ questions similaires marquées merged)
           └─ discard
                       │
          page « Base du chatbot » : rechercher, corriger, supprimer les fiches
```

## Choix techniques

- **Index vectoriel HNSW** si la dimension le permet (bge-m3 : 1024). pgvector
  n'indexe pas au-delà de 2000 dimensions (bge-multilingual-gemma2 de l'université :
  3584) : parcours exact dans ce cas.
- **Vérification de la KB par le LLM** : la similarité seule confond des problèmes
  voisins (« VPN lent » ≈ « VPN ne se connecte pas » : 0,81) et rate des
  reformulations (« vpn depuis chez moi » : 0,79). Sur 10 questions de test :
  6/10 avec un seuil unique à 0,80, 10/10 avec la vérification (+1 à 3 s).
- **Reranking** : par serveur dédié si `RERANK_URL` est défini, sinon par similarité
  cosinus des embeddings (question vs extraits web).
- **Tables créées au démarrage** de l'API (`Base.metadata.create_all`), puis
  migrations idempotentes (`ALTER TABLE … ADD COLUMN IF NOT EXISTS`, `main.py`).
- **Le chatbot apprend des techniciens** : la solution d'un ticket ouvert par
  le chatbot (y compris quand une fiche de la base avait été refusée) part en
  relecture, pré-remplie, avec l'option de remplacer la fiche fautive.
- **Doublons** : l'embedding de chaque question est conservé ; la relecture
  regroupe les questions proches et signale la fiche existante la plus proche.
- **Saisies GLPI** : GLPI 10 échappe automatiquement `$_POST`/`$_GET` ; le plugin
  annule cela (`Sanitizer::unsanitize`) avant d'envoyer du texte brut à l'API.
- **Tolérance aux pannes** : si les embeddings ou le reranker sont indisponibles,
  le pipeline continue (sans KB / dans l'ordre du moteur de recherche). Seule
  l'absence du LLM renvoie une erreur 503. Connexions limitées à 5 s ;
  LLM 200 s max (12B partiellement sur CPU), sous le Timeout Apache de 300 s.
- **Sécurité** : l'id utilisateur vient toujours de la session GLPI côté PHP ;
  l'API vérifie que la conversation appartient à l'utilisateur. Les pages de
  relecture et `ajax/review.php` exigent le droit de modifier les tickets
  (profils technicien et plus). Le jeton CSRF est envoyé dans l'en-tête
  `X-Glpi-Csrf-Token`, vérifié par GLPI pour les URL `/plugins/chatbot/ajax/`.
- L'API n'est pas authentifiée : elle doit rester sur le réseau Docker
  (le port 8000 n'est publié que pour le développement).
