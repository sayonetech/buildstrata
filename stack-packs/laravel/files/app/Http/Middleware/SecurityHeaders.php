<?php

namespace App\Http\Middleware;

use Closure;
use Illuminate\Http\Request;
use Symfony\Component\HttpFoundation\Response;

/**
 * Security headers on every answer (G7). A route that sets its own keeps it. HSTS is sent in production only: a
 * browser that sees it on localhost refuses plain HTTP there for a year.
 * https://owasp.org/www-project-secure-headers/
 */
class SecurityHeaders
{
    public const HEADERS = [
        'X-Content-Type-Options' => 'nosniff',
        'X-Frame-Options' => 'DENY',
        'Referrer-Policy' => 'strict-origin-when-cross-origin',
        // A JSON API loads nothing: no scripts, no frames.
        'Content-Security-Policy' => "default-src 'none'; frame-ancestors 'none'",
    ];

    // The API reference page runs Scalar's script and styles from the CDN, with its fonts.
    public const DOCS_CSP = "default-src 'self'; script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
        ."style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net https://fonts.scalar.com; "
        ."font-src 'self' https://fonts.scalar.com; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'";

    public const HSTS = 'max-age=31536000; includeSubDomains';

    public function handle(Request $request, Closure $next): Response
    {
        $response = $next($request);
        $headers = self::HEADERS;
        if ($request->is('api/v1/docs')) {
            $headers['Content-Security-Policy'] = self::DOCS_CSP;
        }
        if (app()->isProduction()) {
            $headers['Strict-Transport-Security'] = self::HSTS;
        }
        foreach ($headers as $name => $value) {
            if (! $response->headers->has($name)) {
                $response->headers->set($name, $value);
            }
        }

        return $response;
    }
}
