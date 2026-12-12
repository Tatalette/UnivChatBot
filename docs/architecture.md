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
/ask ──► KB (similarité cosinus ≥ SIMILARITY_THRESHOLD) ?
          ├─ oui : réponse "kb"
          └─ non : web ► rerank ► LLM : réponse "web+llm"
                                   │
          conversation.status = proposed
                 │
     ┌───────────┴────────────┐
 /validate                 /reject
 status = accepted         status = rejected + ticket GLPI (demandeur = utilisateur)
     │                         │
     └── si web+llm : review_status = pending ──┘
                       │
          technicien (page « Relecture chatbot »)
           ├─ approve : review_status = approved, Q/R (corrigée) ajoutée à la KB
           └─ discard : review_status = discarded
```

## Choix techniques

- **Index vectoriel HNSW** si la dimension le permet (bge-m3 : 1024). pgvector
  n'indexe pas au-delà de 2000 dimensions (bge-multilingual-gemma2 de l'université :
  3584) : parcours exact dans ce cas.
- **Reranking** : par serveur dédié si `RERANK_URL` est défini, sinon par similarité
  cosinus des embeddings (question vs extraits web).
- **Tables créées au démarrage** de l'API (`Base.metadata.create_all`).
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
