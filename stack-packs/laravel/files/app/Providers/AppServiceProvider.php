<?php

namespace App\Providers;

use Dedoc\Scramble\Scramble;
use Dedoc\Scramble\Support\Generator\OpenApi;
use Dedoc\Scramble\Support\Generator\Server;
use Illuminate\Cache\RateLimiting\Limit;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\RateLimiter;
use Illuminate\Support\ServiceProvider;

class AppServiceProvider extends ServiceProvider
{
    /**
     * Register any application services.
     */
    public function register(): void
    {
        // The OpenAPI 3.1 document Scramble builds from the code, and its Scalar page (config/scramble.php).
        // The title and server are fixed, so the committed openapi.json is the same on every machine.
        Scramble::configure()
            ->expose(ui: 'api/v1/docs', document: 'api/v1/schema')
            ->withDocumentTransformers(function (OpenApi $openApi): void {
                $openApi->info->title = (string) config('api.title');
                $openApi->servers = [new Server('/')];
            });
    }

    /**
     * Bootstrap any application services.
     */
    public function boot(): void
    {
        // RATE_LIMIT_PER_MINUTE requests a minute per caller on /api/v1 (config/api.php); 429 as a problem.
        RateLimiter::for('api', fn (Request $request) => Limit::perMinute((int) config('api.rate_limit'))
            ->by($request->user()?->getAuthIdentifier() ?? $request->ip()));
    }
}
