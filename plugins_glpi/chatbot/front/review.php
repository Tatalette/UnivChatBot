<?php

use Glpi\Application\View\TemplateRenderer;

include('../../../inc/includes.php');
require_once __DIR__ . '/../inc/helper.php';

Session::checkLoginUser();
if (!chatbot_is_technician()) {
    Html::displayRightError();
}

chatbot_header(__('Relecture chatbot', 'chatbot'), 'PluginChatbotReview');

$items = chatbot_api_call('/review', null, 'GET', 30);
$error = $items['_error'] ?? null;
if ($error !== null) {
    $items = [];
}
foreach ($items as &$item) {
    $item['user_name']   = getUserName($item['glpi_user_id']);
    $item['solver_name'] = $item['solved_by'] ? getUserName($item['solved_by']) : '';
    $item['web_sources'] = array_values(array_filter(
        $item['web_sources'] ?? [],
        fn($u) => preg_match('#^https?://#i', $u) === 1
    ));
}
unset($item);

TemplateRenderer::getInstance()->display('@chatbot/review.html.twig', [
    'items'      => $items,
    'error'      => $error,
    'csrf_token' => Session::getNewCSRFToken(),
    'ajax_url'   => Plugin::getWebDir('chatbot') . '/ajax',
    'ticket_url' => $CFG_GLPI['root_doc'] . '/front/ticket.form.php?id=',
    'kb_url'     => Plugin::getWebDir('chatbot') . '/front/kb.php',
]);

chatbot_footer();
