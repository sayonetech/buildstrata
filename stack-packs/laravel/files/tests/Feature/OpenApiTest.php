<?php

namespace Tests\Feature;

use App\Http\Middleware\SecurityHeaders;
use Tests\TestCase;

/**
 * The API reference builds, and the committed openapi.json still matches the code
 * (`php artisan scramble:export` rewrites it).
 */
class OpenApiTest extends TestCase
{
    public function test_schema_is_openapi_3_1(): void
    {
        $schema = $this->getJson('/api/v1/schema')->assertOk()->json();

        $this->assertStringStartsWith('3.1.', $schema['openapi']);
        $this->assertArrayHasKey('/healthz', $schema['paths']);
    }

    public function test_committed_schema_matches_the_code(): void
    {
        $schema = $this->getJson('/api/v1/schema')->json();
        $committed = json_decode((string) file_get_contents(base_path('openapi.json')), true);

        $this->assertEquals($committed, $schema, 'run: php artisan scramble:export');
    }

    public function test_docs_page(): void
    {
        $this->get('/api/v1/docs')
            ->assertOk()
            ->assertSee('@scalar/api-reference@1.89.0', false)
            ->assertHeader('Content-Security-Policy', SecurityHeaders::DOCS_CSP);
    }

    public function test_no_docs_in_production_by_default(): void
    {
        $this->app->detectEnvironment(fn () => 'production');

        $this->getJson('/api/v1/schema')->assertNotFound();
        $this->get('/api/v1/docs')->assertNotFound();

        config(['api.docs_enabled' => true]);
        $this->getJson('/api/v1/schema')->assertOk();
    }
}
