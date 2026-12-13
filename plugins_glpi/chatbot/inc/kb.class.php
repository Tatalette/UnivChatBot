<?php

/**
 * Entrée de menu « Base du chatbot » : gestion des fiches, techniciens uniquement.
 */
class PluginChatbotKb extends CommonGLPI
{
    public static $rightname = 'ticket';

    public static function getMenuName()
    {
        return __('Base du chatbot', 'chatbot');
    }

    public static function canView()
    {
        return (bool) Session::haveRight('ticket', UPDATE);
    }

    public static function getMenuContent()
    {
        if (!static::canView()) {
            return false;
        }
        return [
            'title' => self::getMenuName(),
            'page'  => '/' . Plugin::getWebDir('chatbot', false) . '/front/kb.php',
            'icon'  => 'ti ti-database',
        ];
    }
}
