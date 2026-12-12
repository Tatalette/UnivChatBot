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

// Questions similaires à traiter en même temps (cases cochées)
$alsoClose = array_values(array_filter(
    array_map('intval', (array) ($_POST['also_close'] ?? [])),
    fn($id) => $id > 0 && $id !== $convId
));

$payload = ['reviewer_id' => $userId, 'also_close' => $alsoClose];
if ($action === 'approve') {
    foreach (['question', 'answer'] as $field) {
        $value = chatbot_input($_POST, $field);
        if ($value !== '') {
            $payload[$field] = $value;
        }
    }
    $replace = (int) ($_POST['replace_qa_id'] ?? 0);
    if ($replace > 0) {
        $payload['replace_qa_id'] = $replace;
    }
}

chatbot_forward(chatbot_api_call("/review/$convId/$action", $payload, 'POST', 60));
