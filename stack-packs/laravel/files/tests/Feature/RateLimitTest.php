<?php

namespace Tests\Feature;

use Illuminate\Support\Facades\Route;
use Tests\TestCase;

/**
 * The rate limit through the real wiring: a route added inside the /api/v1 group the way routes/api.php shows, behind
 * its `throttle:api` middleware and the `api` limiter of AppServiceProvider, with RATE_LIMIT_PER_MINUTE at 1.
 */
class RateLimitTest extends TestCase
{
    public function test_the_api_is_rate_limited_and_the_probes_are_not(): void
    {
        config(['api.rate_limit' => 1]);
        Route::prefix('api/v1')->middleware('throttle:api')->group(function (): void {
            Route::get('ping', fn () => ['pong' => true]);
        });

        $this->getJson('/api/v1/ping')->assertOk();
        $this->getJson('/api/v1/ping')->assertStatus(429)
            ->assertHeader('Retry-After')
            ->assertJsonPath('code', 'too_many_requests');
        foreach (range(1, 3) as $_) { // the probes are never limited
            $this->getJson('/healthz')->assertOk();
            $this->assertNotSame(429, $this->getJson('/readyz')->status());
        }
    }
}
