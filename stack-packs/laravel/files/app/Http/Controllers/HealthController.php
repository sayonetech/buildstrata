<?php

namespace App\Http\Controllers;

use Illuminate\Database\Migrations\Migrator;
use Illuminate\Http\JsonResponse;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Log;
use Illuminate\Support\Facades\Redis;
use PDO;
use Throwable;

/**
 * The probes, outside /api/v1 and never rate limited.
 *
 * - GET /healthz (liveness): the process answers. Checks nothing else, so a slow database never restarts the app.
 * - GET /readyz (readiness): the database answers, every migration is applied, and the cache answers when REDIS_URL
 *   is set. 503 with each check's status when one fails. The checks have $timeout seconds together: PHP runs them
 *   one after another, so the database check connects with the time left as its timeout, and a check that ends
 *   late, or has no time left to start, is reported as "timeout". A database that hangs gives 503 in about that
 *   time instead of no answer.
 */
class HealthController extends Controller
{
    private const FINE = ['ok', 'not configured'];

    /** Seconds for all the checks together. */
    public static float $timeout = 3.0;

    /**
     * Liveness.
     *
     * @return array{status: string}
     */
    public function healthz(): array
    {
        return ['status' => 'ok'];
    }

    /**
     * Readiness: 200, or 503 with `checks` naming the one that failed.
     */
    public function readyz(Migrator $migrator): JsonResponse
    {
        $deadline = microtime(true) + self::$timeout;
        $checks = [];
        foreach ([
            'database' => fn (float $left, array $done): string => $this->database($left),
            // the migrations are read from the database: not asked when it did not answer
            'migrations' => fn (float $left, array $done): string => ($done['database'] ?? null) === 'ok'
                ? $this->migrations($migrator) : 'not checked',
            'cache' => fn (float $left, array $done): string => $this->cache(),
        ] as $name => $check) {
            $left = $deadline - microtime(true);
            if ($left <= 0) {
                $checks[$name] = 'timeout';

                continue;
            }
            try {
                $checks[$name] = $check($left, $checks);
            } catch (Throwable $e) { // a probe reports every failure, whatever it is
                Log::warning("readiness check {$name} failed: {$e->getMessage()}");
                $checks[$name] = 'error';
            }
            if (microtime(true) > $deadline) {
                Log::warning("readiness check {$name} took over ".self::$timeout.'s');
                $checks[$name] = 'timeout';
            }
        }
        $ready = array_diff($checks, self::FINE) === [];

        return response()->json(['status' => $ready ? 'ok' : 'unavailable', 'checks' => $checks], $ready ? 200 : 503);
    }

    /**
     * A server database is asked over a connection of its own, made with the time left as its connect timeout, so a
     * database that hangs cannot hold the probe longer. SQLite is a local file: the app's own connection.
     */
    private function database(float $left): string
    {
        $settings = DB::connection()->getConfig();
        if (! in_array($settings['driver'] ?? null, ['pgsql', 'mysql'], true)) {
            DB::select('select 1');

            return 'ok';
        }
        $settings['options'] = array_replace($settings['options'] ?? [], [PDO::ATTR_TIMEOUT => max(1, (int) floor($left))]);
        config(['database.connections.readyz' => $settings]);
        try {
            DB::connection('readyz')->select('select 1');
        } finally {
            DB::purge('readyz');
        }

        return 'ok';
    }

    private function migrations(Migrator $migrator): string
    {
        if (! $migrator->repositoryExists()) {
            return 'pending';
        }
        $files = array_keys($migrator->getMigrationFiles([database_path('migrations'), ...$migrator->paths()]));
        $ran = $migrator->getRepository()->getRan();

        return array_diff($files, $ran) === [] ? 'ok' : 'pending';
    }

    private function cache(): string
    {
        if (! config('database.redis.default.url')) {
            return 'not configured';
        }

        return Redis::connection()->ping() ? 'ok' : 'no answer';
    }
}
