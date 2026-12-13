# Sécurité

Le chatbot ne gère pas l'authentification : les utilisateurs sont déjà
connectés à GLPI, et seul le plugin GLPI appelle l'API. La sécurité repose
donc sur trois points : l'API ne doit répondre qu'au plugin, le plugin doit
vérifier la session et les droits, et le contenu venu d'Internet ne doit
jamais atteindre le réseau interne ni les utilisateurs sans contrôle.

## Ce qui est protégé, et comment

| Risque | Mesure | Où |
|---|---|---|
| Appel direct de l'API depuis le réseau : questions ou **tickets au nom de n'importe quel utilisateur** (`glpi_user_id` est transmis par l'appelant), validation de réponses, suppression de fiches | Clé partagée `CHATBOT_API_KEY` exigée sur toutes les routes sauf `/health` (en-tête `X-Chatbot-Key`, comparaison à temps constant). L'API refuse de démarrer sans clé ou avec une clé faible. | `api/security.py`, `main.py` |
| Port de l'API ouvert sur le réseau | Port 8000 publié sur `127.0.0.1` seulement ; GLPI passe par le réseau Docker interne | `docker-compose.yml` |
| Usurpation d'identité depuis le navigateur | L'id utilisateur vient de la session GLPI côté serveur, jamais du navigateur ; l'API vérifie qu'une conversation (ou un tour précédent) appartient à l'utilisateur (404 sinon) | `ajax/*.php`, `api/_common.py`, `pipeline.ask` |
| CSRF | Jeton GLPI dans l'en-tête `X-Glpi-Csrf-Token`, vérifié par GLPI pour toute URL `/plugins/chatbot/ajax/` | plugin |
| Accès d'un utilisateur aux pages technicien | Droit GLPI `ticket` / `UPDATE` exigé pour la relecture, la base du chatbot et leurs appels ajax (403 sinon) | `chatbot_is_technician()` |
| Injection HTML/JS dans le chat ou la relecture (réponse du LLM, page web, article GLPI) | Bulles du chat remplies avec `textContent` ; échappement automatique de Twig ; liens des sources limités à `http(s)` ; HTML des tickets échappé | templates, `services/glpi.py` |
| Lecture de pages internes par le chatbot (SSRF) : un résultat de recherche ou une redirection vers `http://glpi`, `localhost`, `192.168.x.x`, `169.254.169.254`… | Chaque adresse (redirections comprises) est résolue et refusée si elle n'est pas publique ; `http`/`https` uniquement ; 5 redirections max ; 2 Mo max par page | `services/web_pages.py` |
| Saturation du LLM (une question à la fois) par un utilisateur ou un script | 10 questions par utilisateur et par 5 minutes (`ASK_RATE_LIMIT`, `ASK_RATE_WINDOW`), sinon 429 | `api/ratelimit.py` |
| Diffusion de procédures internes | Import GLPI limité aux articles de la **FAQ** (`GLPI_KB_FAQ_ONLY`) | `services/glpi_kb.py` |
| Réponse de l'IA fausse ou dangereuse | Aucune réponse de l'IA n'entre dans la base sans relecture d'un technicien ; consignes du LLM : ne jamais demander de mot de passe, ne jamais conseiller de désactiver une protection (double authentification, antivirus, pare-feu), ne pas reprendre les identifiants d'autres établissements | `services/llm.py`, relecture |
| Secrets dans le dépôt | Jetons GLPI, clé d'API et mots de passe des bases dans `.env` (ignoré par git) ; `.env.example` ne contient que `changeme` ; historique git vérifié | `.gitignore`, `docker-compose.yml` |

## Avant une mise en service

1. Générer une clé d'API :
   `python -c "import secrets; print(secrets.token_urlsafe(32))"` → `CHATBOT_API_KEY`.
2. Choisir les mots de passe des bases (`POSTGRES_PASSWORD`, `GLPI_DB_PASSWORD`,
   `GLPI_DB_ROOT_PASSWORD`) **avant** le premier démarrage.
3. Changer les mots de passe des comptes GLPI par défaut (`glpi`, `tech`,
   `normal`, `post-only`) ou les désactiver ; GLPI l'indique sur sa page d'accueil.
4. Servir GLPI en HTTPS (reverse proxy) : le port 8080 est en HTTP simple.
5. Donner au jeton d'API GLPI un compte dédié avec les seuls droits utiles
   (créer des tickets, lire la base de connaissances), plutôt que `glpi`.

## Risques restants (connus)

- **Injection de consignes par une page web** : une page lue par le chatbot
  peut contenir des instructions destinées au LLM. L'effet est limité à la
  réponse affichée (pas d'action automatique, pas d'accès à des données) et
  toute réponse de l'IA passe par la relecture technicien avant d'entrer dans
  la base. Elle reste néanmoins visible par l'utilisateur qui a posé la question.
- **Réponses de l'IA non relues** : l'utilisateur voit la réponse avant la
  relecture. Les consignes du LLM réduisent le risque sans l'annuler ; le bouton
  « Non, contacter un technicien » reste toujours disponible.
- **Rebinding DNS** : l'adresse est vérifiée puis résolue une seconde fois par
  le client HTTP ; un serveur DNS malveillant pourrait répondre différemment.
  Risque faible (il faut contrôler un domaine qui sort dans les résultats).
- **Limite de débit en mémoire** : remise à zéro au redémarrage de l'API, et
  valable pour un seul processus.
- **Données personnelles** : les questions, réponses et ids GLPI sont conservés
  sans limite de durée dans PostgreSQL, et les journaux de l'API contiennent les
  questions. Une durée de conservation est à définir avec le DPO (RGPD).
