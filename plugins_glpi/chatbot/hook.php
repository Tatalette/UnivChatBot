<?php

use Glpi\RichText\RichText;

function plugin_chatbot_install(): bool
{
    // Pas de table à créer (l'état vit dans le FastAPI / PostgreSQL)
    return true;
}

function plugin_chatbot_uninstall(): bool
{
    return true;
}

/**
 * Hook item_add sur ITILSolution : quand un technicien ajoute une solution à
 * un ticket ouvert par le chatbot, elle est transmise au service pour être
 * relue et capitalisée dans la base de connaissances.
 * Ne doit jamais bloquer GLPI : en cas d'erreur, on journalise seulement.
 */
function plugin_chatbot_item_add_solution(CommonDBTM $item): void
{
    if (($item->fields['itemtype'] ?? '') !== 'Ticket') {
        return;
    }
    require_once __DIR__ . '/inc/helper.php';

    $text = trim(RichText::getTextFromHtml($item->fields['content'] ?? '', true, false, false, true));
    if ($text === '') {
        return;
    }

    $ticketId = (int) $item->fields['items_id'];
    $result = chatbot_api_call(
        "/tickets/$ticketId/solution",
        ['content' => $text, 'solver_id' => (int) ($item->fields['users_id'] ?? Session::getLoginUserID())],
        'POST',
        5
    );
    // 404 = ticket non créé par le chatbot : cas normal, rien à signaler
    if (isset($result['_error']) && ($result['_status'] ?? 0) !== 404) {
        Toolbox::logInFile('chatbot', "Solution du ticket $ticketId non transmise : {$result['_error']}\n");
    }
}
