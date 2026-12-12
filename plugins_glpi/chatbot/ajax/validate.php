<?php

include('../../../inc/includes.php');
require_once __DIR__ . '/../inc/helper.php';

$userId = chatbot_require_auth();

$convId = (int) ($_POST['conversation_id'] ?? 0);
if ($convId <= 0) {
    chatbot_json_response(['error' => 'conversation_id manquant'], 400);
}

chatbot_forward(chatbot_api_call('/validate', [
    'conversation_id' => $convId,
    'glpi_user_id'    => $userId,
]));
