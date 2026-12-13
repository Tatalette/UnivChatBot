# Architecture

```
Navigateur ──► GLPI 10 (plugin chatbot) ──► API FastAPI ──► PostgreSQL + pgvector
   (session GLPI,     │   ajax/*.php          │              (KB + conversations)
    jeton CSRF)       │                       ├──► IA de l'université (VPN) :
                      │                       │      LLM         gemma3-4b-it
                      │                       │      embeddings  bge-multilingual-gemma2
                      │                       │      reranker    bge-reranker-v2-gemma
                      │                       ├──► Recherche web (ddgs) + lecture des pages
                      ◄── API REST GLPI ◄─────┘    (création des tickets)
```

## Conteneurs (`docker-compose.yml`)

| Service    | Rôle                                   | Port  |
|------------|----------------------------------------|-------|
| `glpi`     | GLPI 10.0.28 + plugin monté en lecture | 8080  |
| `glpi-db`  | MariaDB de GLPI                         | –     |
| `postgres` | pgvector : KB et conversations          | –     |
| `chatbot`  | API FastAPI                             | 8000  |

## Cycle de vie d'une question

```
/ask ──► politesse (« Bonjour », « merci ») : réponse toute faite, rien n'est enregistré
  │
  ├─ suite de discussion (parent_id) : le LLM reformule le message en question
  │  autonome (« toujours pas » -> « Mon VPN … affiche toujours une erreur de
  │  passerelle ») ; fiches et pages déjà proposées dans la discussion écartées
  ▼
 KB : similarité cosinus de la meilleure fiche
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
  6/10 avec un seuil unique à 0,80, 10/10 avec la vérification par gemma3:12b,
  9/10 avec qwen3:8b en moins de 0,5 s (`scripts/eval_kb.py`).
- **Recherche web** : `ddgs`, avec plusieurs moteurs interrogés **en parallèle**
  (`WEB_SEARCH_BACKENDS`, défaut bing, google, yahoo, yandex) ; le premier
  résultat non vide l'emporte, puis seconde tournée avec la question simplifiée.
  Chaque moteur échoue souvent et au hasard (blocage des requêtes en rafale) :
  en les essayant l'un après l'autre, 5 réponses sur 15 de l'évaluation avaient
  été rédigées sans aucune source.
- **Lecture des pages** : les pages trouvées sont téléchargées (trafilatura),
  découpées en passages de ~900 caractères, présélectionnées par mots-clés
  (16 max.) puis classées ; les sites de confiance (`WEB_TRUSTED_DOMAINS`)
  reçoivent un bonus, les réseaux sociaux sont ignorés.
- **Reranking** : par serveur dédié si `RERANK_URL` est défini, sinon par similarité
  cosinus des embeddings (question vs passages).
- **Import de la FAQ GLPI** : synchronisation à la demande (bouton dans *Base du
  chatbot*), par l'API REST de GLPI. `qa.glpi_kb_id` relie la fiche à l'article,
  `qa.glpi_date_mod` évite de réécraser une fiche dont l'article n'a pas changé.
  Seuls les articles de la FAQ sont importés : les autres peuvent être des
  procédures internes qu'il ne faut pas montrer aux utilisateurs. Le HTML des
  articles est converti en texte (listes numérotées, puces, liens), les images
  sont ignorées.
- **Discussion à plusieurs tours** : chaque tour est une ligne `conversation`
  reliée au précédent (`parent_id`) ; `standalone_question` garde la question
  reformulée, utilisée pour la recherche, la relecture et le titre du ticket.
  Les fiches et pages déjà proposées sont écartées : sinon le modèle redonnait
  les mêmes étapes, même avec la consigne de ne pas les répéter.
- **Garde-fous après génération** (`services/safety.py`) : la consigne « ne
  jamais conseiller de désactiver une protection » ne suffit pas (qwen3:8b a
  répondu « Désactivez temporairement votre antivirus » à une question piège de
  l'évaluation). Une étape qui conseille de désactiver antivirus, pare-feu,
  double authentification… est retirée et remplacée par un renvoi vers un
  technicien ; les impératifs tutoyés en début d'étape sont mis au vouvoiement.
- **Qwen 3 sans « réflexion »** (branche LLMLocal) : `LLM_NO_THINK=true` envoie
  `reasoning_effort: "none"` (Ollama ignore l'interrupteur `/no_think`). Sans ça,
  le modèle produit des centaines de jetons de raisonnement avant de répondre.
  Inutile avec gemma3 (`LLM_NO_THINK=false` sur main).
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
  LLM 200 s max (modèle local partiellement sur CPU), sous le Timeout Apache de 300 s.
- **Sécurité** : l'id utilisateur vient toujours de la session GLPI côté PHP ;
  l'API vérifie que la conversation appartient à l'utilisateur. Les pages de
  relecture et `ajax/review.php` exigent le droit de modifier les tickets
  (profils technicien et plus). Le jeton CSRF est envoyé dans l'en-tête
  `X-Glpi-Csrf-Token`, vérifié par GLPI pour les URL `/plugins/chatbot/ajax/`.
- L'API n'est pas authentifiée : elle doit rester sur le réseau Docker
  (le port 8000 n'est publié que pour le développement).
