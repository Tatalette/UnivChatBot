<?php

/**
 * Entrée de menu « Statistiques chatbot » : réservée aux techniciens.
 */
class PluginChatbotStats extends CommonGLPI
{
    public static $rightname = 'ticket';

    public static function getMenuName()
    {
        return __('Statistiques chatbot', 'chatbot');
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
            'page'  => '/' . Plugin::getWebDir('chatbot', false) . '/front/stats.php',
            'icon'  => 'ti ti-chart-bar',
        ];
    }
}
