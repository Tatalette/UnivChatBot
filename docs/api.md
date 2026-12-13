# API du service chatbot

Base : `http://localhost:8000` (depuis GLPI : `http://chatbot:8000`).
Documentation interactive : `http://localhost:8000/docs`.

L'API n'est appelée que par le plugin GLPI, qui vérifie la session de
l'utilisateur et transmet son id GLPI. Chaque appel doit porter la clé
partagée : en-tête `X-Chatbot-Key: <CHATBOT_API_KEY>` (sinon `401`), sauf
`GET /health`. Le port 8000 n'est ouvert qu'en local (`127.0.0.1`).

```bash
curl -s -H "X-Chatbot-Key: $CHATBOT_API_KEY" localhost:8000/review/count
```

`/ask` est limité à 10 questions par utilisateur et par 5 minutes (`429` au-delà).

## Côté utilisateur

### `POST /ask`
```json
{ "question": "Mon VPN ne marche pas", "glpi_user_id": 42, "parent_id": null }
```
`parent_id` (optionnel) : `conversation_id` de la réponse précédente, pour une
suite de discussion (« ça ne marche toujours pas »). Le message est alors
reformulé en question autonome à partir des 3 derniers tours, une fiche de la
base ou une page web déjà proposée dans la discussion n'est pas reproposée, et
le LLM reçoit l'historique.

Réponse :
```json
{
  "status": "found_in_kb | proposed | chat",
  "answer": "…",
  "source": "kb | web+llm | chat",
  "conversation_id": 12,
  "web_sources": ["https://…"]
}
```
`chat` : simple politesse (« Bonjour », « merci »), réponse toute faite,
`conversation_id` nul, rien n'est enregistré.

Erreurs : `404` si `parent_id` est inconnu ou appartient à un autre utilisateur,
`503` si le LLM est injoignable.

### `POST /validate` – l'utilisateur accepte la réponse
```json
{ "conversation_id": 12, "glpi_user_id": 42 }
```
- réponse `kb` : incrémente le compteur de satisfaction de la Q/R ;
- réponse `web+llm` : passe en relecture technicien (`review_status = pending`).

### `POST /reject` – l'utilisateur refuse la réponse
Même entrée. Crée un ticket GLPI au nom de l'utilisateur et renvoie
`{"ok": true, "ticket_id": 123}`. Une réponse `web+llm` passe aussi en relecture.
Pour une suite de discussion, le ticket a pour titre la question reformulée et
contient le message tapé ainsi que les échanges précédents (10 au plus).

Erreurs : `404` conversation inconnue ou d'un autre utilisateur, `409` avis déjà donné,
`502` GLPI injoignable.

## Côté technicien

### `GET /review` · `GET /review/count`
Éléments à relire, solutions de techniciens en premier :
- nouvelles réponses `web+llm` (acceptées ou refusées par l'utilisateur) ;
- tickets résolus par un technicien (`technician_solution`).

Chaque élément donne aussi une aide à la décision : `similar` (autres questions
en attente à ≥ 80 % de similarité), `served_qa` (fiche servie puis refusée),
`closest_kb` (fiche existante la plus proche, ≥ 70 %).

### `POST /review/{conversation_id}/approve`
```json
{
  "reviewer_id": 4,
  "question": "(optionnel, corrigée)",
  "answer": "(optionnel ; par défaut la solution du technicien, sinon la réponse IA)",
  "replace_qa_id": 12,
  "also_close": [15, 18]
}
```
Sans `replace_qa_id` : nouvelle fiche (source `ticket` si solution de technicien,
sinon `web+llm`). Avec : la réponse de la fiche existante est remplacée.
`also_close` : questions similaires marquées `merged` avec celle-ci.

### `POST /review/{conversation_id}/discard`
```json
{ "reviewer_id": 4, "also_close": [15] }
```
`409` si déjà traitée.

### Base de connaissances
- `GET /kb?q=&limit=50&offset=0` : `{"total": 42, "items": [...]}` (recherche texte)
- `PUT /kb/{qa_id}` : `{"editor_id": 4, "question": "…", "answer": "…"}`
  (une question modifiée est ré-encodée)
- `DELETE /kb/{qa_id}`
- `POST /kb/import-glpi` : synchronise avec la FAQ de la base de connaissances
  GLPI (une fiche par article publié, question = titre). Réponse :
  `{"created": 2, "updated": 1, "unchanged": 10, "deleted": 0, "ignored": 3, "message": "…"}`.
  Un article modifié dans GLPI met sa fiche à jour ; un article supprimé, retiré
  de la FAQ ou hors période de publication supprime sa fiche ; les articles
  hors FAQ sont ignorés (`GLPI_KB_FAQ_ONLY=false` pour tout importer).
  `502` si GLPI ou les embeddings sont injoignables (rien n'est modifié).

### `GET /stats?days=30`
Tableau de bord (page *Statistiques chatbot*), `days` entre 1 et 365 :
`totals` (questions, acceptées, refusées, sans avis, tickets, `resolution_rate`
= acceptées / (acceptées + refusées), `kb_share`), `by_source` (`kb` et `web`,
avec temps de réponse médian et 90e centile en ms), `per_day` (tous les jours de
la période, même vides), `top_qa` (fiches les plus acceptées), `kb.by_source`
(fiches par origine et ajoutées sur la période), `review` (en attente, décisions
de la période), `recent_rejected` (5 derniers refus). Les politesses ne sont pas
enregistrées, donc pas comptées.

## Côté GLPI

### `POST /tickets/{ticket_id}/solution`
Appelé par le plugin (hook `item_add` sur `ITILSolution`) quand un technicien
ajoute une solution à un ticket :
```json
{ "content": "texte brut de la solution", "solver_id": 4 }
```
`404` si le ticket n'a pas été ouvert par le chatbot (ignoré par le plugin).
La conversation repasse en relecture, sauf si elle a déjà été capitalisée.

## Diagnostic

### `GET /health`
```json
{ "db": "ok", "embeddings": "ok", "llm": "ok", "rerank": "ok", "glpi": "ok" }
```
`timeout (VPN connecté ?)` indique en général que le VPN n'est pas actif.
