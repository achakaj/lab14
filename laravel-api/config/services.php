<?php

return [

    /*
    |--------------------------------------------------------------------------
    | Third Party Services
    |--------------------------------------------------------------------------
    |
    | This file is for storing the credentials for third party services such
    | as Mailgun, Postmark, AWS and more. This file provides the de facto
    | location for this type of information, allowing packages to have
    | a conventional file to locate the various service credentials.
    |
    */

    'postmark' => [
        'key' => env('POSTMARK_API_KEY'),
    ],

    'resend' => [
        'key' => env('RESEND_API_KEY'),
    ],

    'ses' => [
        'key' => env('AWS_ACCESS_KEY_ID'),
        'secret' => env('AWS_SECRET_ACCESS_KEY'),
        'region' => env('AWS_DEFAULT_REGION', 'us-east-1'),
    ],

    'slack' => [
        'notifications' => [
            'bot_user_oauth_token' => env('SLACK_BOT_USER_OAUTH_TOKEN'),
            'channel' => env('SLACK_BOT_USER_DEFAULT_CHANNEL'),
        ],
    ],

    // cle API de l'exercice 2 (jamais en dur dans le code)
    'api_key' => env('API_KEY', ''),

    // lab 14 : jeton optionnel pour /metrics (vide = ouvert dans le reseau Docker)
    'metrics_token' => env('METRICS_TOKEN', ''),

    // lab 14 : stockage des metriques Prometheus (apcu partage entre workers FPM, memory pour les tests)
    'prometheus_storage' => env('PROMETHEUS_STORAGE', 'apcu'),

    // lab 14 : endpoints de debug (scenario erreur 500), jamais en production
    'debug_endpoints' => (bool) env('ENABLE_DEBUG_ENDPOINTS', false),

    // lab 14 : page de statut PHP-FPM servie par nginx en local (127.0.0.1 seulement)
    'fpm_status_url' => env('FPM_STATUS_URL', ''),

];
