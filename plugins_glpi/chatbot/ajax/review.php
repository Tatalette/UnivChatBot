<?php

include('../../../inc/includes.php');
require_once __DIR__ . '/../inc/helper.php';

$userId = chatbot_require_auth();
if (!chatbot_is_technician()) {
    chatbot_json_response(['error' => 'Réservé aux techniciens'], 403);
}

$convId = (int) ($_POST['conversation_id'] ?? 0);
$action = $_POST['action'] ?? '';
if ($convId <= 0 || !in_array($action, ['approve', 'discard'], true)) {
    chatbot_json_response(['error' => 'Paramètres invalides'], 400);
}

$payload = ['reviewer_id' => $userId];
if ($action === 'approve') {
    foreach (['question', 'answer'] as $field) {
        $value = chatbot_input($_POST, $field);
        if ($value !== '') {
            $payload[$field] = $value;
        }
    }
}

chatbot_forward(chatbot_api_call("/review/$convId/$action", $payload));
