<?php

/**
 * Entrée de menu « Relecture chatbot » : réservée aux techniciens.
 */
class PluginChatbotReview extends CommonGLPI
{
    public static $rightname = 'ticket';

    public static function getMenuName()
    {
        return __('Relecture chatbot', 'chatbot');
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
            'page'  => '/' . Plugin::getWebDir('chatbot', false) . '/front/review.php',
            'icon'  => 'ti ti-checklist',
        ];
    }
}
