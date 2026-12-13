<?php

use Glpi\Plugin\Hooks;

define('PLUGIN_CHATBOT_VERSION', '0.3.0');
define('PLUGIN_CHATBOT_MIN_GLPI', '10.0.0');
define('PLUGIN_CHATBOT_MAX_GLPI', '10.0.99');

function plugin_init_chatbot(): void
{
    global $PLUGIN_HOOKS;

    $PLUGIN_HOOKS['csrf_compliant']['chatbot'] = true;

    // Solution ajoutée à un ticket -> relecture pour la base de connaissances
    $PLUGIN_HOOKS[Hooks::ITEM_ADD]['chatbot'] = [
        'ITILSolution' => 'plugin_chatbot_item_add_solution',
    ];

    if (Session::getLoginUserID()) {
        // Interface standard : menu Assistance
        $PLUGIN_HOOKS[Hooks::MENU_TOADD]['chatbot'] = [
            'helpdesk' => ['PluginChatbotMenu', 'PluginChatbotReview', 'PluginChatbotKb', 'PluginChatbotStats'],
        ];
        // Interface simplifiée (Self-Service)
        $PLUGIN_HOOKS[Hooks::HELPDESK_MENU_ENTRY]['chatbot']      = '/front/chatbot.php';
        $PLUGIN_HOOKS[Hooks::HELPDESK_MENU_ENTRY_ICON]['chatbot'] = 'ti ti-robot';
    }
}

function plugin_version_chatbot(): array
{
    return [
        'name'           => 'Chatbot IA',
        'version'        => PLUGIN_CHATBOT_VERSION,
        'author'         => 'Binôme M2',
        'license'        => 'GPLv2+',
        'homepage'       => 'https://github.com/Tatalette/UnivChatBot',
        'requirements'   => [
            'glpi' => [
                'min' => PLUGIN_CHATBOT_MIN_GLPI,
                'max' => PLUGIN_CHATBOT_MAX_GLPI,
            ],
            'php' => [
                'exts' => ['curl' => ['required' => true]],
            ],
        ],
    ];
}

function plugin_chatbot_check_prerequisites(): bool
{
    return true;
}

function plugin_chatbot_check_config($verbose = false): bool
{
    return true;
}
