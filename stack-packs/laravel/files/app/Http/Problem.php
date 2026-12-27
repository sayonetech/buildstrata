<?php

namespace App\Http;

use App\Exceptions\ApiError;
use Illuminate\Auth\AuthenticationException;
use Illuminate\Foundation\Configuration\Exceptions;
use Illuminate\Http\JsonResponse;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\Context;
use Illuminate\Support\Str;
use Illuminate\Validation\ValidationException;
use Symfony\Component\HttpFoundation\Response;
use Symfony\Component\HttpKernel\Exception\HttpExceptionInterface;
use Throwable;

/**
 * API errors as RFC 9457 problem details (application/problem+json), with an error `code` and the `request_id`.
 *
 *     {"type": "about:blank", "title": "Not Found", "status": 404, "detail": "Not Found",
 *      "instance": "/api/v1/things/9", "code": "not_found", "request_id": "..."}
 *
 * A validation error adds `errors`, the field messages. Call abort(404) or throw an HttpException in a route;
 * `code` is the status phrase in snake case unless you throw ApiError with your own. Document each `code` in docs/.
 * https://www.rfc-editor.org/rfc/rfc9457
 */
final class Problem
{
    public const CONTENT_TYPE = 'application/problem+json';

    public static function register(Exceptions $exceptions): void
    {
        $exceptions->render(fn (Throwable $e, Request $request) => self::render($e, $request));
    }

    public static function render(Throwable $e, Request $request): JsonResponse
    {
        if ($e instanceof ValidationException) {
            return self::make($request, 422, 'The request has invalid fields.', 'invalid', ['errors' => $e->errors()]);
        }
        if ($e instanceof AuthenticationException) {
            return self::make($request, 401, 'Sign in first.', 'unauthenticated');
        }
        if ($e instanceof HttpExceptionInterface) {
            $status = $e->getStatusCode();
            $detail = $e->getMessage() !== '' ? $e->getMessage() : self::title($status);
            $code = $e instanceof ApiError ? $e->problemCode : null;

            return self::make($request, $status, $detail, $code)->withHeaders($e->getHeaders());
        }

        // Anything else: Laravel has logged it (and Sentry has it when set up); the caller sees no details.
        return self::make($request, 500, 'The server could not complete the request.', 'server_error');
    }

    /** @param  array<string, mixed>  $extra */
    public static function make(Request $request, int $status, string $detail, ?string $code = null, array $extra = []): JsonResponse
    {
        $body = [
            'type' => 'about:blank',
            'title' => self::title($status),
            'status' => $status,
            'detail' => $detail,
            'instance' => '/'.ltrim($request->path(), '/'),
            'code' => $code ?? Str::snake(str_replace(['-', "'"], ' ', self::title($status))),
            'request_id' => Context::get('request_id'),
            ...$extra,
        ];

        return new JsonResponse($body, $status, ['Content-Type' => self::CONTENT_TYPE]);
    }

    private static function title(int $status): string
    {
        return Response::$statusTexts[$status] ?? 'Error';
    }
}
