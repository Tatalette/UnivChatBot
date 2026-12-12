<?php

use Glpi\Application\View\TemplateRenderer;

include('../../../inc/includes.php');
require_once __DIR__ . '/../inc/helper.php';

Session::checkLoginUser();

chatbot_header(__('Chatbot IA', 'chatbot'), 'PluginChatbotMenu');

TemplateRenderer::getInstance()->display('@chatbot/chatbot.html.twig', [
    'csrf_token' => Session::getNewCSRFToken(),
    'ajax_url'   => Plugin::getWebDir('chatbot') . '/ajax',
]);

chatbot_footer();
