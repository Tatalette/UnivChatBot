<?php
/**
 * URL du service FastAPI depuis le conteneur GLPI.
 * Les deux sont sur le réseau Docker `glpi-net`, donc `chatbot` est résolu
 * automatiquement par Docker DNS.
 */
return [
    'api_url' => getenv('CHATBOT_API_URL') ?: 'http://chatbot:8000',
    // Clé partagée avec l'API (variable d'environnement du conteneur GLPI,
    // issue du .env : jamais dans le dépôt)
    'api_key' => getenv('CHATBOT_API_KEY') ?: '',
];