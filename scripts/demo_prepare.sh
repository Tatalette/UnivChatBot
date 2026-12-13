#!/usr/bin/env bash
# Prépare une démonstration : vérifie les services (dont l'IA : VPN connecté
# sur main, Ollama sur LLMLocal), la base de démo, et préchauffe les modèles
# (avec Ollama, sinon la première question attend ~30 s leur chargement).
# À lancer ~10 min avant la démo.
#
#   ./scripts/demo_prepare.sh
set -euo pipefail
cd "$(dirname "$0")/.."

API="${API:-http://localhost:8000}"
KEY="${CHATBOT_API_KEY:-$(grep -m1 '^CHATBOT_API_KEY=' .env | cut -d= -f2-)}"
ok()   { printf '  \033[32m✔\033[0m %s\n' "$1"; }
fail() { printf '  \033[31m✘\033[0m %s\n' "$1"; exit 1; }

echo "1. Conteneurs"
docker compose up -d >/dev/null 2>&1 || fail "docker compose up a échoué (Docker démarré ?)"
for i in $(seq 1 30); do curl -sf "$API/health" >/dev/null 2>&1 && break; sleep 2; done
ok "pile démarrée"

echo "2. Services"
health=$(curl -s "$API/health")
echo "$health" | python3 -c '
import json, sys
h = json.load(sys.stdin)
bad = {k: v for k, v in h.items() if v not in ("ok", "via embeddings")}
if any("timeout" in str(v) for v in bad.values()):
    print("     -> serveurs IA injoignables : VPN de l université connecté ?")
for k, v in h.items():
    print(f"     {k:15} {v}")
sys.exit(1 if bad else 0)' || fail "un service ne répond pas (voir ci-dessus)"
ok "tous les services répondent"

echo "3. Base de connaissances"
count=$(curl -s -H "X-Chatbot-Key: $KEY" "$API/kb?limit=1" | python3 -c 'import json,sys; print(json.load(sys.stdin)["total"])')
if [ "$count" -eq 0 ]; then
  docker compose exec -T chatbot python - < scripts/seed_kb.py >/dev/null
  ok "base vide : fiches de démonstration ajoutées"
else
  ok "$count fiche(s) dans la base"
fi

echo "4. Préchauffage des modèles (embeddings + LLM)"
start=$(date +%s)
docker compose exec -T chatbot python -c "
from chatbot.services import embeddings, llm
embeddings.embed('préchauffage')
llm._chat([{'role': 'user', 'content': 'Réponds OK'}], max_tokens=5, temperature=0)
" 2>/dev/null || fail "le LLM ne répond pas"
ok "modèles chargés en $(( $(date +%s) - start )) s"
if docker compose ps --services 2>/dev/null | grep -qx ollama; then
  docker compose exec -T ollama ollama ps | sed 's/^/     /'
fi

echo "5. Accès Internet (recherche web)"
if docker compose exec -T chatbot python -c "
from chatbot.services import web_search
import sys
sys.exit(0 if web_search.search('installer LibreOffice Mac', 3) else 1)" 2>/dev/null; then
  ok "la recherche web répond"
else
  printf '  \033[33m!\033[0m recherche web indisponible : les réponses IA seront génériques\n'
fi

echo
echo "Prêt. GLPI : http://localhost:8080 (comptes normal / tech)."
