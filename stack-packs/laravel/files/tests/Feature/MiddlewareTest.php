<?php

namespace Tests\Feature;

use App\Http\Middleware\RequestId;
use App\Http\Middleware\SecurityHeaders;
use Tests\TestCase;

class MiddlewareTest extends TestCase
{
    public function test_request_id_kept_when_valid(): void
    {
        $this->getJson('/healthz', [RequestId::HEADER => 'abc-123'])->assertHeader(RequestId::HEADER, 'abc-123');
    }

    public function test_request_id_made_when_missing_or_invalid(): void
    {
        $made = $this->getJson('/healthz')->headers->get(RequestId::HEADER);
        $replaced = $this->getJson('/healthz', [RequestId::HEADER => 'bad id;'])->headers->get(RequestId::HEADER);

        $this->assertSame(36, strlen((string) $made));
        $this->assertSame(36, strlen((string) $replaced));
        $this->assertNotSame($made, $replaced);
    }

    public function test_security_headers_without_hsts_outside_production(): void
    {
        $response = $this->getJson('/healthz');

        foreach (SecurityHeaders::HEADERS as $name => $value) {
            $response->assertHeader($name, $value);
        }
        $response->assertHeaderMissing('Strict-Transport-Security');
    }

    public function test_hsts_in_production(): void
    {
        $this->app->detectEnvironment(fn () => 'production');

        $this->getJson('/healthz')->assertHeader('Strict-Transport-Security', SecurityHeaders::HSTS);
    }

    public function test_cors_lets_the_configured_origin_in(): void
    {
        config(['cors.allowed_origins' => ['http://localhost:5173']]);

        $this->getJson('/api/v1/schema', ['Origin' => 'http://localhost:5173'])
            ->assertHeader('Access-Control-Allow-Origin', 'http://localhost:5173');
    }
}
