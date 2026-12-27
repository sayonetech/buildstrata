package com.example.app.health;

/**
 * One thing GET /readyz checks. Every bean of this type is run, in {@code @Order}; add one for each service the app
 * cannot work without (the cache, a queue).
 */
public interface ReadinessCheck {

    /** The key in the response's {@code checks}. */
    String name();

    /**
     * Returns when the service answers. Throws {@link CheckFailed} with a short reason that is safe to show, or any
     * other exception, which the response shows as {@code error} and the log keeps.
     */
    void check() throws Exception;
}
