package com.example.app.health

/**
 * One thing GET /readyz checks. Every bean of this type is run, in `@Order`; add one for each service the app
 * cannot work without (the cache, a queue).
 */
interface ReadinessCheck {
    /** The key in the response's `checks`. */
    val name: String

    /**
     * Returns when the service answers. Throws [CheckFailed] with a short reason that is safe to show, or any other
     * exception, which the response shows as `error` and the log keeps.
     */
    fun check()
}
