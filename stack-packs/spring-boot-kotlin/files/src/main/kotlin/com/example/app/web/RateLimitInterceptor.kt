package com.example.app.web

import jakarta.servlet.http.HttpServletRequest
import jakarta.servlet.http.HttpServletResponse
import org.springframework.beans.factory.annotation.Autowired
import org.springframework.beans.factory.annotation.Value
import org.springframework.http.HttpHeaders
import org.springframework.http.HttpStatus
import org.springframework.http.ProblemDetail
import org.springframework.stereotype.Component
import org.springframework.web.ErrorResponseException
import org.springframework.web.servlet.HandlerInterceptor
import java.time.Clock
import java.util.concurrent.ConcurrentHashMap
import java.util.concurrent.atomic.AtomicInteger

/**
 * At most RATE_LIMIT_PER_MINUTE (default 300) API requests a minute from one client address, counted in this
 * process; past it, 429 with Retry-After. The address is the connection's, never a header the caller sends; behind a
 * load balancer set FORWARD_HEADERS_STRATEGY=native so it is the client's (application.properties). With several
 * instances, count in a shared store (Redis) or at the proxy instead.
 */
@Component
class RateLimitInterceptor internal constructor(
    private val limit: Int,
    private val clock: Clock,
) : HandlerInterceptor {
    @Autowired
    constructor(
        @Value("\${RATE_LIMIT_PER_MINUTE:300}") limit: Int,
    ) : this(limit, Clock.systemUTC())

    private val counts = ConcurrentHashMap<String, AtomicInteger>()
    private var window = -1L

    override fun preHandle(
        request: HttpServletRequest,
        response: HttpServletResponse,
        handler: Any,
    ): Boolean {
        val now = clock.millis()
        synchronized(this) {
            if (now / MINUTE != window) {
                window = now / MINUTE
                counts.clear()
            }
        }
        val seen = counts.computeIfAbsent(request.remoteAddr) { AtomicInteger() }.incrementAndGet()
        if (seen <= limit) {
            return true
        }
        val tooMany =
            ErrorResponseException(
                HttpStatus.TOO_MANY_REQUESTS,
                ProblemDetail.forStatusAndDetail(HttpStatus.TOO_MANY_REQUESTS, "Too many requests; try again later."),
                null,
            )
        tooMany.headers.set(HttpHeaders.RETRY_AFTER, ((MINUTE - now % MINUTE + 999) / 1000).toString())
        throw tooMany
    }

    /** Forgets every count, for tests. */
    internal fun reset() {
        counts.clear()
    }

    private companion object {
        private const val MINUTE = 60_000L
    }
}
