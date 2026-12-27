<?php

use App\Http\Controllers\HealthController;
use Illuminate\Support\Facades\Route;

// The probes: outside /api/v1, never rate limited (app/Http/Controllers/HealthController.php).
Route::get('/healthz', [HealthController::class, 'healthz']);
Route::get('/readyz', [HealthController::class, 'readyz']);

// Version 1 of the API: every route under /api/v1, no trailing slash. A breaking change goes into /api/v2 with
// notice before v1 is removed. Add each part as a controller under app/Http/Controllers/Api/V1, for example:
//     Route::apiResource('bookings', BookingController::class);
// The OpenAPI document (/api/v1/schema) and its Scalar page (/api/v1/docs) are Scramble's (AppServiceProvider).
Route::prefix('api/v1')->middleware('throttle:api')->group(function (): void {
    //
});
