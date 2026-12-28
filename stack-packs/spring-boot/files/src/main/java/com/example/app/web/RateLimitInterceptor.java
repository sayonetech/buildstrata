package com.example.app.web;

import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import java.time.Clock;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.atomic.AtomicInteger;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.HttpHeaders;
import org.springframework.http.HttpStatus;
import org.springframework.http.ProblemDetail;
import org.springframework.stereotype.Component;
import org.springframework.web.ErrorResponseException;
import org.springframework.web.servlet.HandlerInterceptor;

/**
 * At most RATE_LIMIT_PER_MINUTE (default 300) API requests a minute from one client address, counted in this
 * process; past it, 429 with Retry-After. The address is the connection's, never a header the caller sends; behind a
 * load balancer set FORWARD_HEADERS_STRATEGY=native so it is the client's (application.properties). With several
 * instances, count in a shared store (Redis) or at the proxy instead.
 */
@Component
public class RateLimitInterceptor implements HandlerInterceptor {

    private static final long MINUTE = 60_000;

    private final int limit;
    private final Clock clock;
    private final Map<String, AtomicInteger> counts = new ConcurrentHashMap<>();
    private long window = -1;

    @Autowired
    public RateLimitInterceptor(@Value("${RATE_LIMIT_PER_MINUTE:300}") int limit) {
        this(limit, Clock.systemUTC());
    }

    RateLimitInterceptor(int limit, Clock clock) {
        this.limit = limit;
        this.clock = clock;
    }

    @Override
    public boolean preHandle(HttpServletRequest request, HttpServletResponse response, Object handler) {
        long now = clock.millis();
        synchronized (this) {
            if (now / MINUTE != window) {
                window = now / MINUTE;
                counts.clear();
            }
        }
        int seen = counts.computeIfAbsent(request.getRemoteAddr(), k -> new AtomicInteger())
                .incrementAndGet();
        if (seen <= limit) {
            return true;
        }
        ErrorResponseException tooMany = new ErrorResponseException(
                HttpStatus.TOO_MANY_REQUESTS,
                ProblemDetail.forStatusAndDetail(HttpStatus.TOO_MANY_REQUESTS, "Too many requests; try again later."),
                null);
        tooMany.getHeaders().set(HttpHeaders.RETRY_AFTER, String.valueOf((MINUTE - now % MINUTE + 999) / 1000));
        throw tooMany;
    }

    /** Forgets every count, for tests. */
    void reset() {
        counts.clear();
    }
}
