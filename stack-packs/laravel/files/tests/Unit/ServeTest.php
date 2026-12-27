<?php

namespace Tests\Unit;

use App\Console\Commands\Serve;
use PHPUnit\Framework\TestCase;

class ServeTest extends TestCase
{
    protected function tearDown(): void
    {
        putenv('PORT');
        putenv('SERVER_PORT');
    }

    public function test_port_comes_from_port(): void
    {
        putenv('PORT=9123');
        putenv('SERVER_PORT=9999');

        $this->assertSame('9123', (new Serve)->getDefinition()->getOption('port')->getDefault());
    }

    public function test_server_port_when_port_is_unset(): void
    {
        putenv('PORT');
        putenv('SERVER_PORT=9999');

        $this->assertSame('9999', (new Serve)->getDefinition()->getOption('port')->getDefault());
    }
}
