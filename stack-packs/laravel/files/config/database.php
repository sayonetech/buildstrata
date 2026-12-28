<?php

use Illuminate\Support\Str;
use Pdo\Mysql;

// The database. DATABASE_URL picks it (postgres://, mysql://); unset, a local SQLite file
// (database/database.sqlite, made by the first `php artisan migrate --force`). DB_CONNECTION and the DB_* variables
// still work as Laravel documents them; SQL Server is set with DB_CONNECTION=sqlsrv and DB_HOST, DB_DATABASE, ...
$url = env('DB_URL', env('DATABASE_URL'));
$driver = match (strtolower((string) parse_url((string) $url, PHP_URL_SCHEME))) {
    'postgres', 'postgresql', 'pgsql' => 'pgsql',
    'mysql', 'mariadb' => 'mysql',
    default => 'sqlite',
};

// A database that hangs fails the request instead of holding it: seconds to connect (PDO::ATTR_TIMEOUT), and
// milliseconds per statement. HealthController's /readyz connects with a shorter timeout of its own.
$connectTimeout = 5;
$statementTimeout = 30000;

return [
    'default' => env('DB_CONNECTION', $driver),

    'connections' => [
        'sqlite' => [
            'driver' => 'sqlite',
            'database' => env('DB_DATABASE', database_path('database.sqlite')),
            'prefix' => '',
            'foreign_key_constraints' => env('DB_FOREIGN_KEYS', true),
            'busy_timeout' => null,
            'journal_mode' => null,
            'synchronous' => null,
            'transaction_mode' => 'DEFERRED',
        ],

        'pgsql' => [
            'driver' => 'pgsql',
            'url' => $url,
            'host' => env('DB_HOST', '127.0.0.1'),
            'port' => env('DB_PORT', '5432'),
            'database' => env('DB_DATABASE', 'laravel'),
            'username' => env('DB_USERNAME', 'root'),
            'password' => env('DB_PASSWORD', ''),
            'charset' => env('DB_CHARSET', 'utf8'),
            'prefix' => '',
            'prefix_indexes' => true,
            'search_path' => 'public',
            'sslmode' => env('DB_SSLMODE', 'prefer'),
            'options' => [PDO::ATTR_TIMEOUT => $connectTimeout],
            // sent with the connection (options='-c statement_timeout=...'), so every session has it
            'server_options' => ['statement_timeout' => $statementTimeout],
        ],

        'mysql' => [
            'driver' => 'mysql',
            'url' => $url,
            'host' => env('DB_HOST', '127.0.0.1'),
            'port' => env('DB_PORT', '3306'),
            'database' => env('DB_DATABASE', 'laravel'),
            'username' => env('DB_USERNAME', 'root'),
            'password' => env('DB_PASSWORD', ''),
            'unix_socket' => env('DB_SOCKET', ''),
            'charset' => env('DB_CHARSET', 'utf8mb4'),
            'collation' => env('DB_COLLATION', 'utf8mb4_unicode_ci'),
            'prefix' => '',
            'prefix_indexes' => true,
            'strict' => true,
            'engine' => null,
            // MySQL has no statement timeout for every statement: max_execution_time stops a SELECT that runs longer.
            'options' => extension_loaded('pdo_mysql') ? [
                PDO::ATTR_TIMEOUT => $connectTimeout,
                (PHP_VERSION_ID >= 80400 ? Mysql::ATTR_INIT_COMMAND : PDO::MYSQL_ATTR_INIT_COMMAND) => "SET SESSION max_execution_time = {$statementTimeout}",
            ] : [],
        ],

        'sqlsrv' => [
            'driver' => 'sqlsrv',
            'host' => env('DB_HOST', 'localhost'),
            'port' => env('DB_PORT', '1433'),
            'database' => env('DB_DATABASE', 'laravel'),
            'username' => env('DB_USERNAME', 'sa'),
            'password' => env('DB_PASSWORD', ''),
            'charset' => env('DB_CHARSET', 'utf8'),
            'prefix' => '',
            'prefix_indexes' => true,
        ],
    ],

    'migrations' => [
        'table' => 'migrations',
        'update_date_on_publish' => true,
    ],

    // Redis (D5): REDIS_URL. Predis is the client, so no PHP extension is needed.
    'redis' => [
        'client' => env('REDIS_CLIENT', 'predis'),

        'options' => [
            'cluster' => env('REDIS_CLUSTER', 'redis'),
            'prefix' => env('REDIS_PREFIX', Str::slug((string) env('APP_NAME', 'laravel')).'-database-'),
        ],

        'default' => [
            'url' => env('REDIS_URL'),
            'database' => env('REDIS_DB', '0'),
        ],

        'cache' => [
            'url' => env('REDIS_URL'),
            'database' => env('REDIS_CACHE_DB', '1'),
        ],
    ],
];
