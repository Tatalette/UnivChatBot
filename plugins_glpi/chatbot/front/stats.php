<?php

use Glpi\Application\View\TemplateRenderer;

include('../../../inc/includes.php');
require_once __DIR__ . '/../inc/helper.php';

Session::checkLoginUser();
if (!chatbot_is_technician()) {
    Html::displayRightError();
}

chatbot_header(__('Statistiques chatbot', 'chatbot'), 'PluginChatbotStats');

$days = (int) ($_GET['days'] ?? 30);
if (!in_array($days, [7, 30, 90], true)) {
    $days = 30;
}

$stats = chatbot_api_call('/stats?days=' . $days, null, 'GET', 15);
$error = $stats['_error'] ?? null;

TemplateRenderer::getInstance()->display('@chatbot/stats.html.twig', [
    'stats'      => $error ? null : $stats,
    'error'      => $error,
    'days'       => $days,
    'ticket_url' => $CFG_GLPI['root_doc'] . '/front/ticket.form.php?id=',
    'kb_url'     => Plugin::getWebDir('chatbot') . '/front/kb.php',
    'review_url' => Plugin::getWebDir('chatbot') . '/front/review.php',
]);

chatbot_footer();
