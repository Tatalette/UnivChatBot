<?php

/**
 * Entrée de menu « Chatbot IA » (interface standard, menu Assistance).
 * Les utilisateurs de l'interface simplifiée passent par helpdesk_menu_entry.
 */
class PluginChatbotMenu extends CommonGLPI
{
    public static $rightname = '';

    public static function getMenuName()
    {
        return __('Chatbot IA', 'chatbot');
    }

    public static function canView()
    {
        return Session::getLoginUserID() !== false;
    }

    public static function getMenuContent()
    {
        if (!static::canView()) {
            return false;
        }
        return [
            'title' => self::getMenuName(),
            'page'  => '/' . Plugin::getWebDir('chatbot', false) . '/front/chatbot.php',
            'icon'  => 'ti ti-robot',
        ];
    }
}
