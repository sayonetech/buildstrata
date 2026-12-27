<?php

namespace Tests\Feature;

use App\Exceptions\ApiError;
use App\Http\Problem;
use Illuminate\Auth\AuthenticationException;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\Route;
use RuntimeException;
use Tests\TestCase;

class ProblemTest extends TestCase
{
    protected function setUp(): void
    {
        parent::setUp();
        Route::post('/api/v1/test/things', fn (Request $request) => $request->validate(['name' => 'required']));
        Route::get('/api/v1/test/taken', fn () => throw new ApiError(409, 'The slot is taken.', 'slot_taken'));
        Route::get('/api/v1/test/login', fn () => throw new AuthenticationException);
        Route::get('/api/v1/test/boom', fn () => throw new RuntimeException('secret detail'));
    }

    public function test_not_found_is_a_problem(): void
    {
        $response = $this->getJson('/api/v1/nothing-here', ['X-Request-ID' => 'req-1']);

        $response->assertNotFound()->assertHeader('Content-Type', Problem::CONTENT_TYPE)->assertJson([
            'type' => 'about:blank',
            'title' => 'Not Found',
            'status' => 404,
            'instance' => '/api/v1/nothing-here',
            'code' => 'not_found',
            'request_id' => 'req-1',
        ]);
    }

    public function test_validation_errors_name_the_fields(): void
    {
        $this->postJson('/api/v1/test/things', [])
            ->assertUnprocessable()
            ->assertJsonPath('code', 'invalid')
            ->assertJsonStructure(['errors' => ['name']]);
    }

    public function test_an_api_error_keeps_its_code(): void
    {
        $this->getJson('/api/v1/test/taken')
            ->assertStatus(409)
            ->assertJsonPath('code', 'slot_taken')
            ->assertJsonPath('detail', 'The slot is taken.');
    }

    public function test_unauthenticated(): void
    {
        $this->getJson('/api/v1/test/login')->assertUnauthorized()->assertJsonPath('code', 'unauthenticated');
    }

    public function test_method_not_allowed_keeps_the_allow_header(): void
    {
        $this->postJson('/healthz')->assertStatus(405)->assertHeader('Allow')->assertJsonPath('code', 'method_not_allowed');
    }

    public function test_an_unhandled_error_tells_nothing(): void
    {
        $response = $this->getJson('/api/v1/test/boom');

        $response->assertStatus(500)->assertJsonPath('code', 'server_error');
        $this->assertStringNotContainsString('secret detail', (string) $response->getContent());
    }
}
