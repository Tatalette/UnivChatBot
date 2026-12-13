#!/usr/bin/env bash
# Test de bout en bout de l'API (stack lancée + modèles prêts + KB amorcée).
# ATTENTION : crée un vrai ticket GLPI et une fiche dans la base de connaissances.
# À lancer sur un environnement de test, puis supprimer ces données si besoin.
set -euo pipefail

API="${API:-http://localhost:8000}"
USER_ID="${USER_ID:-2}"   # id GLPI d'un utilisateur existant (2 = glpi)
TECH_ID="${TECH_ID:-4}"   # id GLPI d'un technicien (4 = tech)

# Clé partagée (comme le plugin GLPI), lue dans .env si absente de l'environnement
KEY="${CHATBOT_API_KEY:-$(grep -m1 '^CHATBOT_API_KEY=' "$(dirname "$0")/../.env" | cut -d= -f2-)}"
post() { curl -s -X POST "$API$1" -H "Content-Type: application/json" -H "X-Chatbot-Key: $KEY" -d "$2"; }

echo "=== 1. health ==="
curl -s "$API/health" | jq

echo -e "\n=== 2. question connue (doit matcher la KB) ==="
post /ask "{\"question\":\"Mon VPN ne se connecte pas\",\"glpi_user_id\":$USER_ID}" | jq

echo -e "\n=== 3. question nouvelle (web + LLM), acceptée par l'utilisateur ==="
RESP=$(post /ask "{\"question\":\"Comment installer Microsoft Teams sur Linux ?\",\"glpi_user_id\":$USER_ID}")
echo "$RESP" | jq
CONV=$(echo "$RESP" | jq -r '.conversation_id')
post /validate "{\"conversation_id\":$CONV,\"glpi_user_id\":$USER_ID}" | jq

echo -e "\n=== 4. question nouvelle refusée -> ticket GLPI + relecture ==="
RESP2=$(post /ask "{\"question\":\"Le projecteur de l amphi Fesch ne s allume pas\",\"glpi_user_id\":$USER_ID}")
echo "$RESP2" | jq
CONV2=$(echo "$RESP2" | jq -r '.conversation_id')
post /reject "{\"conversation_id\":$CONV2,\"glpi_user_id\":$USER_ID}" | jq

echo -e "\n=== 5. file de relecture technicien ==="
curl -s -H "X-Chatbot-Key: $KEY" "$API/review" | jq

echo -e "\n=== 6. le technicien corrige et valide la 1re, écarte la 2e ==="
post "/review/$CONV/approve" "{\"reviewer_id\":$TECH_ID,\"answer\":\"Utilisez la version web de Teams (https://teams.microsoft.com) dans Chrome ou Edge : le client Teams pour Linux n'est plus maintenu.\"}" | jq
post "/review/$CONV2/discard" "{\"reviewer_id\":$TECH_ID}" | jq

echo -e "\n=== 7. la question validée sort maintenant de la KB ==="
post /ask "{\"question\":\"Comment installer Microsoft Teams sur Linux ?\",\"glpi_user_id\":$USER_ID}" | jq '.status, .source'
