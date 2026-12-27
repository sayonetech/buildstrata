<?php

// Exits 0 once the app answers on /healthz: the dev container's health check (docker-compose.yml):
// `php scripts/healthcheck.php`.
$port = getenv('PORT') ?: '8000';
$context = stream_context_create(['http' => ['timeout' => 3, 'ignore_errors' => true]]);
$body = @file_get_contents("http://127.0.0.1:{$port}/healthz", false, $context);
$status = isset($http_response_header[0]) ? (int) explode(' ', $http_response_header[0])[1] : 0;

exit($body !== false && $status === 200 ? 0 : 1);
