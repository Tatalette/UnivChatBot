<?php

use Glpi\Application\View\TemplateRenderer;

include('../../../inc/includes.php');
require_once __DIR__ . '/../inc/helper.php';

Session::checkLoginUser();
if (!chatbot_is_technician()) {
    Html::displayRightError();
}

chatbot_header(__('Base du chatbot', 'chatbot'), 'PluginChatbotKb');

$perPage = 25;
$q       = chatbot_input($_GET, 'q');
$page    = max(1, (int) ($_GET['page'] ?? 1));

$data  = chatbot_api_call('/kb?' . http_build_query([
    'q' => $q, 'limit' => $perPage, 'offset' => ($page - 1) * $perPage,
]), null, 'GET', 15);
$error = $data['_error'] ?? null;
$items = $error ? [] : $data['items'];
$total = $error ? 0 : (int) $data['total'];

foreach ($items as &$item) {
    $item['reviewer_name'] = $item['reviewed_by'] ? getUserName($item['reviewed_by']) : '';
}
unset($item);

$pending = chatbot_api_call('/review/count', null, 'GET', 5)['pending'] ?? null;

TemplateRenderer::getInstance()->display('@chatbot/kb.html.twig', [
    'items'      => $items,
    'error'      => $error,
    'q'          => $q,
    'page'       => $page,
    'pages'      => max(1, (int) ceil($total / $perPage)),
    'total'      => $total,
    'pending'    => $pending,
    'review_url' => Plugin::getWebDir('chatbot') . '/front/review.php',
    'glpi_kb_url' => $CFG_GLPI['root_doc'] . '/front/knowbaseitem.form.php?id=',
    'csrf_token' => Session::getNewCSRFToken(),
    'ajax_url'   => Plugin::getWebDir('chatbot') . '/ajax',
]);

chatbot_footer();
