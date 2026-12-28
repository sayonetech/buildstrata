<?php

namespace Tests\Feature;

use App\Http\Controllers\HealthController;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Redis;
use Mockery;
use PDO;
use RuntimeException;
use Tests\TestCase;

class HealthTest extends TestCase
{
    use RefreshDatabase;

    protected function tearDown(): void
    {
        HealthController::$timeout = 3.0;
        parent::tearDown();
    }

    public function test_healthz_answers(): void
    {
        $this->getJson('/healthz')->assertOk()->assertExactJson(['status' => 'ok']);
    }

    public function test_readyz_checks_the_database_and_the_migrations(): void
    {
        $this->getJson('/readyz')->assertOk()->assertJson([
            'status' => 'ok',
            'checks' => ['database' => 'ok', 'migrations' => 'ok', 'cache' => 'not configured'],
        ]);
    }

    public function test_readyz_reports_pending_migrations(): void
    {
        DB::table('migrations')->delete();

        $this->getJson('/readyz')->assertStatus(503)->assertJsonPath('checks.migrations', 'pending');
    }

    public function test_readyz_reports_a_missing_migrations_table(): void
    {
        DB::getSchemaBuilder()->drop('migrations');

        $this->getJson('/readyz')->assertStatus(503)->assertJsonPath('checks.migrations', 'pending');
    }

    public function test_readyz_reports_a_database_that_does_not_answer(): void
    {
        DB::shouldReceive('select')->andThrow(new RuntimeException('down'));

        $this->getJson('/readyz')->assertStatus(503)->assertJson([
            'status' => 'unavailable',
            'checks' => ['database' => 'error'],
        ]);
    }

    public function test_readyz_checks_the_cache_when_redis_is_set(): void
    {
        config(['database.redis.default.url' => 'redis://cache:6379/0']);
        $connection = Mockery::mock();
        $connection->shouldReceive('ping')->andReturn(true, false);
        Redis::shouldReceive('connection')->andReturn($connection);

        $this->getJson('/readyz')->assertOk()->assertJsonPath('checks.cache', 'ok');
        $this->getJson('/readyz')->assertStatus(503)->assertJsonPath('checks.cache', 'no answer');
    }

    public function test_readyz_answers_within_its_deadline_when_the_database_is_slow(): void
    {
        HealthController::$timeout = 0.05;
        DB::listen(fn () => usleep(100_000)); // every query takes 0.1 s more

        $started = microtime(true);
        $this->getJson('/readyz')->assertStatus(503)->assertJson([
            'status' => 'unavailable',
            'checks' => ['database' => 'timeout', 'migrations' => 'timeout', 'cache' => 'timeout'],
        ]);
        $this->assertLessThan(1, microtime(true) - $started);
    }

    public function test_a_database_that_hangs_fails_in_seconds(): void
    {
        $this->assertSame(5, config('database.connections.pgsql.options')[PDO::ATTR_TIMEOUT]);
        $this->assertSame(['statement_timeout' => 30000], config('database.connections.pgsql.server_options'));
    }
}
