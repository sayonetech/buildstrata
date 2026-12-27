<?php

namespace App\Exceptions;

use Symfony\Component\HttpKernel\Exception\HttpException;

/**
 * An HTTP error with its own problem `code`: `throw new ApiError(409, 'The slot is taken.', 'slot_taken');`
 */
class ApiError extends HttpException
{
    /** @param  array<string, string>  $headers */
    public function __construct(int $status, string $detail, public readonly string $problemCode, array $headers = [])
    {
        parent::__construct($status, $detail, null, $headers);
    }
}
