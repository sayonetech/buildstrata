<?php

namespace App\Http\Controllers;

use Illuminate\Database\Migrations\Migrator;
use Illuminate\Http\JsonResponse;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Log;
use Illuminate\Support\Facades\Redis;
use Throwable;

/**
 * The probes, outside /api/v1 and never rate limited.
 *
 * - GET /healthz (liveness): the process answers. Checks nothing else, so a slow database never restarts the app.
 * - GET /readyz (readiness): the database answers, every migration is applied, and the cache answers when REDIS_URL
 *   is set. 503 with each check's status when one fails.
 */
class HealthController extends Controller
{
    private const FINE = ['ok', 'not configured'];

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
        $checks = [];
        foreach ([
            'database' => fn (): string => $this->database(),
            'migrations' => fn (): string => $this->migrations($migrator),
            'cache' => fn (): string => $this->cache(),
        ] as $name => $check) {
            try {
                $checks[$name] = $check();
            } catch (Throwable $e) { // a probe reports every failure, whatever it is
                Log::warning("readiness check {$name} failed: {$e->getMessage()}");
                $checks[$name] = 'error';
            }
        }
        $ready = array_diff($checks, self::FINE) === [];

        return response()->json(['status' => $ready ? 'ok' : 'unavailable', 'checks' => $checks], $ready ? 200 : 503);
    }

    private function database(): string
    {
        DB::select('select 1');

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
