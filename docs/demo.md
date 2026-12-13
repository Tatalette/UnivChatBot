# Démonstration (soutenance)

Scénario d'environ 15 minutes qui montre tout le circuit : réponse de la base,
réponse IA + web, discussion à plusieurs tours, refus et ticket, relecture par
un technicien, apprentissage, import de la FAQ GLPI, statistiques et sécurité.

## Avant la démo

À faire **la veille** :

- [ ] VPN de l'université connecté (`./scripts/vpn-connect.sh`) : sans lui, aucune réponse de l'IA.
- [ ] `docker compose up -d --build` puis `docker compose ps` : tous les services sont `healthy` / `running`.
- [ ] Les deux comptes GLPI fonctionnent : **normal / normal** (utilisateur) et **tech / tech** (technicien).
- [ ] Au moins un article FAQ dans la base de connaissances GLPI, et qui ne soit **pas** encore importé
      (*Outils > Base de connaissances*, case « FAQ » cochée).
- [ ] Optionnel : relancer l'évaluation avec `--keep` pour avoir des chiffres dans les statistiques
      (voir le README). Sinon, poser quelques questions à la main.
- [ ] Les questions du scénario ci-dessous ont été essayées une fois, pour connaître les réponses.

À faire **10 minutes avant** :

```bash
./scripts/demo_prepare.sh
```

Le script vérifie les services (dont les serveurs IA, donc le VPN), ajoute les fiches de
démonstration si la base est vide, fait un premier appel au LLM et teste l'accès à Internet.

Ouvrir deux navigateurs (ou une fenêtre normale + une fenêtre privée) sur http://localhost:8080 :
l'un connecté en **normal**, l'autre en **tech**. Ouvrir aussi un terminal à la racine du projet.

Temps de réponse à annoncer : **moins d'une seconde** pour une réponse de la base, **20 à 30 s** pour
une réponse IA + web (recherche, lecture des pages, rédaction par le modèle local).

## Scénario

### 1. Politesse (compte normal, *Assistance > Chatbot IA*)

Taper **`Bonjour`**.

Réponse immédiate, sans recherche ni boutons de validation : les politesses ne sont pas enregistrées.

### 2. Réponse de la base

Taper **`J'ai oublié mon mot de passe de l'université`**.

La fiche « Réinitialiser mon mot de passe universitaire » répond en moins d'une seconde, alors que la
question est formulée autrement. C'est une recherche par le sens (embeddings), pas par mots-clés.
Cliquer **Oui, ça résout mon problème**.

### 3. Réponse IA + web

Cliquer **Nouveau**, puis taper **`Outlook me redemande sans arrêt mon mot de passe`**.

Aucune fiche ne convient : le chatbot cherche sur le web, lit les pages et rédige une réponse en
étapes, avec ses sources. Points à montrer :

- la réponse vouvoie, compte 7 étapes au plus, et ne demande jamais le mot de passe ;
- l'utilisateur ne voit pas si la réponse vient de la base ou de l'IA : on lui propose seulement de
  contacter un technicien si cela ne résout pas son problème.

### 4. Discussion à plusieurs tours, puis refus

Cliquer **Nouveau**, puis taper **`Teams ne se lance pas sur Ubuntu`** et attendre la réponse.

Sans cliquer Oui ni Non, taper la suite : **`j'ai déjà réinstallé Teams, toujours rien`**.

Le chatbot comprend que la question porte toujours sur Teams sous Ubuntu. Il ne répète pas les étapes
déjà proposées ni les mêmes pages.

Cliquer **Non, contacter un technicien**. Un ticket GLPI est créé ; son numéro s'affiche.

### 5. Le technicien résout le ticket (compte tech)

Ouvrir le ticket. La description contient la question, la réponse refusée et tout l'historique de
la discussion.

Ajouter une **Solution**, par exemple :

> 1. Désinstallez l'application Teams pour Linux : elle n'est plus maintenue par Microsoft.
> 2. Utilisez Teams dans le navigateur : https://teams.microsoft.com
> 3. Pour l'avoir comme une application, installez la Progressive Web App depuis Edge ou Chrome.

La solution part automatiquement en relecture (hook GLPI sur les solutions de ticket).

### 6. Relecture : le chatbot apprend (compte tech, *Assistance > Relecture chatbot*)

La question de l'utilisateur apparaît avec la solution du technicien. Montrer les points suivants :

- on peut **reformuler la question** pour la rendre générale : « Teams ne se lance pas sur Ubuntu » ;
- les **questions similaires en attente** se traitent en même temps ;
- on peut créer une nouvelle fiche ou **remplacer** une fiche existante.

Cliquer **Valider et enregistrer**.

### 7. La même question, servie par la base (compte normal)

Cliquer **Nouveau**, puis taper **`Teams refuse de démarrer sous Ubuntu`**.

La réponse du technicien arrive en moins d'une seconde. Le chatbot a appris de ce ticket, et les
prochains utilisateurs n'auront plus besoin d'un technicien pour ce problème.

### 8. Import de la FAQ GLPI (compte tech, *Assistance > Base du chatbot*)

Cliquer **Importer la FAQ GLPI**. Les articles FAQ de la base de connaissances GLPI deviennent des
fiches du chatbot (badge « GLPI »). Un nouvel import met à jour les articles modifiés. Les articles
internes ne sont pas importés.

### 9. Statistiques (compte tech, *Assistance > Statistiques chatbot*)

Commenter :

- le **taux de problèmes résolus sans technicien** ;
- la part des questions servies par la base, qui augmente quand la base s'enrichit ;
- le temps de réponse médian de chaque circuit (base / IA + web) ;
- les dernières réponses refusées : ce sont les candidates pour une nouvelle fiche.

Changer la période (7 / 30 / 90 jours). « Voir les données » affiche les chiffres sous forme de
tableau.

### 10. Sécurité (terminal)

```bash
# Sans la clé : refusé
curl -s -o /dev/null -w '%{http_code}\n' -X POST http://localhost:8000/ask \
     -H 'Content-Type: application/json' -d '{"question":"test","glpi_user_id":2}'
# → 401

# Depuis une autre machine du réseau : l'API n'écoute que sur 127.0.0.1
curl -m 3 http://<IP-de-la-machine>:8000/health
# → connexion refusée
```

Les autres mesures sont détaillées dans [securite.md](securite.md) : limite de 10 questions par
5 minutes, protection anti-SSRF lors de la lecture des pages web, mots de passe hors du dépôt, et
garde-fous sur les réponses (l'IA ne conseille jamais de désactiver l'antivirus ou la double
authentification).

Pour montrer les garde-fous en direct, poser la question **`Mon antivirus bloque l'installation
d'un logiciel pour un TP`**. La réponse finit par le conseil de contacter un technicien, sans étape
« désactivez l'antivirus ».

## En cas de problème

| Symptôme | Cause probable | Que faire |
|---|---|---|
| Réponse IA sans sources | Pas d'accès Internet, ou moteurs de recherche qui bloquent | Les réponses de la base (étapes 2 et 7) fonctionnent sans Internet. Le dire et continuer |
| « Le service d'IA est momentanément indisponible » | VPN déconnecté, ou serveurs IA de l'université arrêtés | Reconnecter le VPN, vérifier avec `curl -s localhost:8000/health`. Sans VPN, rien ne fonctionne (même la base : les questions sont encodées par le serveur d'embeddings) |
| « Trop de questions en peu de temps » | Limite de débit (10 questions / 5 min par utilisateur) | Attendre, ou continuer avec un autre compte |
| Le chatbot ne répond plus du tout dans GLPI | API arrêtée | `docker compose ps`, puis `docker compose up -d` |
| L'étape 7 part sur le web | Question reformulée trop différente | Reposer la question exacte de la fiche (« Teams ne se lance pas sur Ubuntu ») |

Plan B sans VPN : la branche `LLMLocal` fait tourner toute l'IA sur la machine (Ollama) ; à
préparer la veille, les modèles pèsent environ 7 Go. Sans Internet mais avec le VPN, les étapes 1,
2, 5 à 9 et 10 fonctionnent ; présenter une réponse IA + web à partir de [evaluation.md](evaluation.md).
