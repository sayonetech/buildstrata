<?php

use App\Http\Middleware\RequestId;
use App\Http\Middleware\SecurityHeaders;
use App\Http\Problem;
use Illuminate\Foundation\Application;
use Illuminate\Foundation\Configuration\Exceptions;
use Illuminate\Foundation\Configuration\Middleware;
use Sentry\Laravel\Integration;

// An API only: every route is in routes/api.php, with no /api prefix added (the probes are /healthz and /readyz,
// the API is /api/v1/...). No session or cookie middleware runs.
$app = Application::configure(basePath: dirname(__DIR__))
    ->withRouting(
        api: __DIR__.'/../routes/api.php',
        commands: __DIR__.'/../routes/console.php',
        apiPrefix: '',
    )
    ->withMiddleware(function (Middleware $middleware): void {
        // first in, last out: every answer, errors included, carries the request id and the security headers
        $middleware->prepend([RequestId::class, SecurityHeaders::class]);
    })
    ->withExceptions(function (Exceptions $exceptions): void {
        Integration::handles($exceptions); // Sentry, only when SENTRY_DSN is set (config/sentry.php)
        Problem::register($exceptions);
    })->create();

// Tests read no .env: phpunit.xml sets APP_ENV=testing, and only .env.testing (not generated) is read then.
if (($_SERVER['APP_ENV'] ?? $_ENV['APP_ENV'] ?? getenv('APP_ENV')) === 'testing') {
    $app->loadEnvironmentFrom('.env.testing');
}

return $app;
