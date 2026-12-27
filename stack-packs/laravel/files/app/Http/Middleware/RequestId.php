<?php

namespace App\Http\Middleware;

use Closure;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\Context;
use Illuminate\Support\Str;
use Symfony\Component\HttpFoundation\Response;

/**
 * One id per request: in the X-Request-ID response header, in API errors and in every log line (Laravel adds the
 * Context to each log record). An incoming X-Request-ID (from a load balancer or the caller) is kept when it is 1 to
 * 255 letters, digits, `_`, `-` or `@`; anything else is replaced by a new UUID.
 */
class RequestId
{
    public const HEADER = 'X-Request-ID';

    public function handle(Request $request, Closure $next): Response
    {
        $incoming = (string) $request->headers->get(self::HEADER, '');
        $id = preg_match('/\A[\w\-@]{1,255}\z/', $incoming) === 1 ? $incoming : (string) Str::uuid();
        Context::add('request_id', $id);

        $response = $next($request);
        $response->headers->set(self::HEADER, $id);

        return $response;
    }
}
