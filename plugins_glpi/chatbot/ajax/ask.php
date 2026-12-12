<?php

include('../../../inc/includes.php');
require_once __DIR__ . '/../inc/helper.php';

$userId = chatbot_require_auth();

$question = chatbot_input($_POST, 'question');
if ($question === '') {
    chatbot_json_response(['error' => 'Question vide'], 400);
}

// L'id utilisateur vient de la session GLPI, jamais du navigateur
chatbot_forward(chatbot_api_call('/ask', [
    'question'     => mb_substr($question, 0, 4000),
    'glpi_user_id' => $userId,
]));
