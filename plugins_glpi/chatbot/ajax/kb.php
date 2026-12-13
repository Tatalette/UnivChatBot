<?php

include('../../../inc/includes.php');
require_once __DIR__ . '/../inc/helper.php';

$userId = chatbot_require_auth();
if (!chatbot_is_technician()) {
    chatbot_json_response(['error' => 'Réservé aux techniciens'], 403);
}

$qaId   = (int) ($_POST['qa_id'] ?? 0);
$action = $_POST['action'] ?? '';

if ($action === 'import_glpi') {
    // Synchronisation avec la FAQ GLPI (peut prendre du temps : embeddings)
    chatbot_forward(chatbot_api_call('/kb/import-glpi', [], 'POST', 280));
}

if ($qaId <= 0 || !in_array($action, ['update', 'delete'], true)) {
    chatbot_json_response(['error' => 'Paramètres invalides'], 400);
}

if ($action === 'delete') {
    chatbot_forward(chatbot_api_call("/kb/$qaId", null, 'DELETE', 15));
}

$payload = ['editor_id' => $userId];
foreach (['question', 'answer'] as $field) {
    $value = chatbot_input($_POST, $field);
    if ($value !== '') {
        $payload[$field] = $value;
    }
}
chatbot_forward(chatbot_api_call("/kb/$qaId", $payload, 'PUT', 60));
