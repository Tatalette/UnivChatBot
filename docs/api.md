# API du service chatbot

Base : `http://localhost:8000` (depuis GLPI : `http://chatbot:8000`).
Documentation interactive : `http://localhost:8000/docs`.

Pas d'authentification : l'API n'est appelée que par le plugin GLPI, qui
vérifie la session de l'utilisateur et transmet son id GLPI.

## Côté utilisateur

### `POST /ask`
```json
{ "question": "Mon VPN ne marche pas", "glpi_user_id": 42 }
```
Réponse :
```json
{
  "status": "found_in_kb | proposed",
  "answer": "…",
  "source": "kb | web+llm",
  "conversation_id": 12,
  "web_sources": ["https://…"]
}
```
`503` si le LLM est injoignable (VPN coupé…).

### `POST /validate` – l'utilisateur accepte la réponse
```json
{ "conversation_id": 12, "glpi_user_id": 42 }
```
- réponse `kb` : incrémente le compteur de satisfaction de la Q/R ;
- réponse `web+llm` : passe en relecture technicien (`review_status = pending`).

### `POST /reject` – l'utilisateur refuse la réponse
Même entrée. Crée un ticket GLPI au nom de l'utilisateur et renvoie
`{"ok": true, "ticket_id": 123}`. Une réponse `web+llm` passe aussi en relecture.

Erreurs : `404` conversation inconnue ou d'un autre utilisateur, `409` avis déjà donné,
`502` GLPI injoignable.

## Côté technicien

### `GET /review`
Liste des nouvelles réponses à relire (acceptées ou refusées par l'utilisateur).

### `POST /review/{conversation_id}/approve`
```json
{ "reviewer_id": 4, "question": "(optionnel, corrigée)", "answer": "(optionnel, corrigée)" }
```
Enregistre la Q/R dans la base de connaissances.

### `POST /review/{conversation_id}/discard`
```json
{ "reviewer_id": 4 }
```
Écarte la réponse. `409` si déjà traitée.

## Diagnostic

### `GET /health`
```json
{ "db": "ok", "embeddings": "ok", "llm": "ok", "rerank": "ok", "glpi": "ok" }
```
`timeout (VPN connecté ?)` indique en général que le VPN n'est pas actif.
