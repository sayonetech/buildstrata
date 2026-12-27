<?php

// The API's own settings, read from the environment. A new variable goes here and in .env.example.
return [
    // the API reference's title (openapi.json)
    'title' => 'API',

    // requests a minute per caller on /api/v1 (AppServiceProvider)
    'rate_limit' => (int) env('RATE_LIMIT_PER_MINUTE', 120),

    // the API reference in production (app/Http/Middleware/ApiDocsEnabled.php); always on elsewhere
    'docs_enabled' => (bool) env('API_DOCS_ENABLED', false),
];
