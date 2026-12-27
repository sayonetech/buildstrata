<?php

namespace App\Console\Commands;

use Illuminate\Foundation\Console\ServeCommand;
use Illuminate\Support\Env;
use Symfony\Component\Console\Attribute\AsCommand;

/**
 * `php artisan serve` on the port in PORT (the same variable every Buildstrata app reads), else SERVER_PORT (Laravel's
 * own), else 8000. `--port` still wins.
 */
#[AsCommand(name: 'serve')]
class Serve extends ServeCommand
{
    public function __construct()
    {
        parent::__construct();
        $this->getDefinition()->getOption('port')->setDefault(Env::get('PORT', Env::get('SERVER_PORT')));
    }
}
