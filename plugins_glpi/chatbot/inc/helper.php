<?php

use Glpi\Toolbox\Sanitizer;

/**
 * Valeur texte reçue du navigateur, telle que saisie.
 * GLPI 10 « assainit » automatiquement $_POST/$_GET (apostrophes échappées,
 * caractères HTML encodés) : on annule cela avant d'envoyer au service, qui
 * stocke du texte brut et l'affiche toujours de façon échappée.
 */
function chatbot_input(array $source, string $key): string
{
    $value = $source[$key] ?? '';
    return is_string($value) ? trim(Sanitizer::unsanitize($value)) : '';
}

/**
 * Appel HTTP vers le service chatbot FastAPI.
 * Retourne le JSON décodé ou ['_error' => '...'] en cas de problème.
 */
function chatbot_api_call(string $path, ?array $payload = null, string $method = 'POST', int $timeout = 280): array
{
    $config = require __DIR__ . '/config.php';
    $url = rtrim($config['api_url'], '/') . $path;

    $ch = curl_init($url);
    $opts = [
        CURLOPT_RETURNTRANSFER => true,
        // 280 s par défaut : > pire cas API (2x30 s embeddings + 200 s LLM),
        // < Timeout Apache (300 s)
        CURLOPT_TIMEOUT        => $timeout,
        CURLOPT_CONNECTTIMEOUT => min(5, $timeout),
        // Clé partagée : l'API refuse tout appel qui ne vient pas du plugin
        CURLOPT_HTTPHEADER     => ['Content-Type: application/json', 'X-Chatbot-Key: ' . $config['api_key']],
        CURLOPT_CUSTOMREQUEST  => $method,
    ];
    if ($method !== 'GET') {
        $opts[CURLOPT_POSTFIELDS] = json_encode($payload ?? new stdClass(), JSON_UNESCAPED_UNICODE);
    }
    curl_setopt_array($ch, $opts);

    $response  = curl_exec($ch);
    $http_code = (int) curl_getinfo($ch, CURLINFO_HTTP_CODE);
    $err       = curl_error($ch);
    curl_close($ch);

    if ($response === false) {
        return ['_error' => 'Connexion impossible au chatbot : ' . $err];
    }

    $data = json_decode($response, true);
    if (!is_array($data)) {
        return ['_error' => 'Réponse non-JSON du chatbot (HTTP ' . $http_code . ')'];
    }
    if ($http_code >= 400) {
        $detail = $data['detail'] ?? ('HTTP ' . $http_code);
        // Erreurs de validation FastAPI : liste d'objets
        return ['_error' => is_string($detail) ? $detail : 'Requête invalide', '_status' => $http_code];
    }
    return $data;
}

/**
 * Réponse JSON standardisée + fin d'exécution.
 */
function chatbot_json_response(array $data, int $status = 200): void
{
    http_response_code($status);
    header('Content-Type: application/json; charset=utf-8');
    echo json_encode($data, JSON_UNESCAPED_UNICODE);
    exit;
}

/**
 * Relaye la réponse de l'API (ou son erreur) au navigateur.
 */
function chatbot_forward(array $data): void
{
    if (isset($data['_error'])) {
        $status = $data['_status'] ?? 502;
        chatbot_json_response(['error' => $data['_error']], $status >= 500 ? 502 : $status);
    }
    chatbot_json_response($data);
}

/**
 * Handlers AJAX : vérifie que l'utilisateur est connecté et retourne son id.
 * Le jeton CSRF (en-tête X-Glpi-Csrf-Token) est déjà vérifié par
 * inc/includes.php de GLPI pour toute URL /plugins/<plugin>/ajax/.
 */
function chatbot_require_auth(): int
{
    if (!Session::getLoginUserID()) {
        chatbot_json_response(['error' => 'Session expirée, reconnectez-vous.'], 401);
    }
    return (int) Session::getLoginUserID();
}

/**
 * Est-ce un technicien ? (droit de modifier les tickets, absent du profil
 * Self-Service)
 */
function chatbot_is_technician(): bool
{
    return (bool) Session::haveRight('ticket', UPDATE);
}

/**
 * En-tête / pied de page adaptés à l'interface (standard ou simplifiée).
 */
function chatbot_header(string $title, string $menu_item): void
{
    if (Session::getCurrentInterface() === 'helpdesk') {
        Html::helpHeader($title);
    } else {
        Html::header($title, $_SERVER['PHP_SELF'], 'helpdesk', $menu_item);
    }
}

function chatbot_footer(): void
{
    if (Session::getCurrentInterface() === 'helpdesk') {
        Html::helpFooter();
    } else {
        Html::footer();
    }
}
