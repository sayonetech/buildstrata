<?php

use App\Http\Middleware\ApiDocsEnabled;

// The API reference: Scramble reads the routes and controllers and writes an OpenAPI 3.1 document, served at
// /api/v1/schema with a Scalar page at /api/v1/docs (AppServiceProvider). `php artisan scramble:export` writes
// openapi.json, which is committed: tests/Feature/OpenApiTest.php fails when it no longer matches the code.
// https://scramble.dedoc.co/
return [
    // the probes and /api/v1 (path segments, so api/v1 also matches api/v1/bookings), not the reference itself
    'api_path' => [
        'include' => ['api/v1', 'healthz', 'readyz'],
        'exclude' => ['api/v1/schema', 'api/v1/docs'],
    ],

    'api_domain' => null,

    'export_path' => 'openapi.json',

    'info' => [
        'version' => env('API_VERSION', '1.0.0'),
        'description' => '',
    ],

    'ui' => [
        'title' => null,
    ],

    'dev_tools' => [
        'enabled' => false,
    ],

    'renderer' => 'scalar',

    'renderers' => [
        'scalar' => [
            'view' => 'scramble::scalar',
            // pinned: change it together with the Content-Security-Policy in app/Http/Middleware/SecurityHeaders.php
            'cdn' => 'https://cdn.jsdelivr.net/npm/@scalar/api-reference@1.89.0',
            'theme' => 'laravel',
            'darkMode' => false,
            'showDeveloperTools' => 'never',
            'agent' => ['disabled' => true],
            'telemetry' => false,
            'credentials' => 'omit',
        ],
    ],

    'servers' => null,

    'enum_cases_description_strategy' => 'description',

    'enum_cases_names_strategy' => false,

    'enum_cases_auto_description_strategy' => false,

    'flatten_deep_query_parameters' => true,

    // on outside production; in production only with API_DOCS_ENABLED=true
    'middleware' => [ApiDocsEnabled::class],

    'extensions' => [],

    'security_strategy' => null,
];
