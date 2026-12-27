package com.example.app.health

/** A readiness check failed for a reason that is safe to show in the response, such as "2 pending". */
class CheckFailed(
    reason: String,
) : RuntimeException(reason)
