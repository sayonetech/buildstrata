<?php

namespace App\Http\Middleware;

use Closure;
use Illuminate\Http\Request;
use Symfony\Component\HttpFoundation\Response;

/**
 * The API reference (/api/v1/schema, /api/v1/docs): on outside production; in production only with
 * API_DOCS_ENABLED=true (config/api.php). Otherwise it is not there: 404.
 */
class ApiDocsEnabled
{
    public function handle(Request $request, Closure $next): Response
    {
        abort_if(app()->isProduction() && ! config('api.docs_enabled'), 404);

        return $next($request);
    }
}
