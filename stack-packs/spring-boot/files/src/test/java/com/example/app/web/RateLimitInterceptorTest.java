package com.example.app.web;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import java.time.Clock;
import java.time.Instant;
import java.time.ZoneId;
import java.time.ZoneOffset;
import org.junit.jupiter.api.Test;
import org.springframework.http.HttpHeaders;
import org.springframework.mock.web.MockHttpServletRequest;
import org.springframework.mock.web.MockHttpServletResponse;
import org.springframework.web.ErrorResponseException;

class RateLimitInterceptorTest {

    /** A clock the test moves. */
    private static final class TestClock extends Clock {
        private Instant now = Instant.parse("2026-01-01T10:00:15Z");

        @Override
        public ZoneId getZone() {
            return ZoneOffset.UTC;
        }

        @Override
        public Clock withZone(ZoneId zone) {
            return this;
        }

        @Override
        public Instant instant() {
            return now;
        }
    }

    private static boolean call(RateLimitInterceptor limiter, String address) {
        return call(limiter, address, null);
    }

    private static boolean call(RateLimitInterceptor limiter, String address, String forwardedFor) {
        MockHttpServletRequest request = new MockHttpServletRequest("GET", "/api/v1/things");
        request.setRemoteAddr(address);
        if (forwardedFor != null) {
            request.addHeader("X-Forwarded-For", forwardedFor);
        }
        return limiter.preHandle(request, new MockHttpServletResponse(), new Object());
    }

    @Test
    void aSpoofedForwardedForDoesNotChangeTheKey() {
        RateLimitInterceptor limiter = new RateLimitInterceptor(2, new TestClock());

        // an untrusted caller sends a new X-Forwarded-For each time: it is still counted by its own address
        assertThat(call(limiter, "203.0.113.5", "1.1.1.1")).isTrue();
        assertThat(call(limiter, "203.0.113.5", "2.2.2.2")).isTrue();
        assertThatThrownBy(() -> call(limiter, "203.0.113.5", "3.3.3.3")).isInstanceOf(ErrorResponseException.class);
    }

    @Test
    void refusesPastTheLimitUntilTheNextMinute() {
        TestClock clock = new TestClock();
        RateLimitInterceptor limiter = new RateLimitInterceptor(2, clock);

        assertThat(call(limiter, "10.0.0.1")).isTrue();
        assertThat(call(limiter, "10.0.0.1")).isTrue();
        assertThat(call(limiter, "10.0.0.2")).isTrue(); // each address has its own count
        assertThatThrownBy(() -> call(limiter, "10.0.0.1")).isInstanceOfSatisfying(ErrorResponseException.class, e -> {
            assertThat(e.getStatusCode().value()).isEqualTo(429);
            assertThat(e.getHeaders().getFirst(HttpHeaders.RETRY_AFTER)).isEqualTo("45");
        });

        clock.now = clock.now.plusSeconds(60);
        assertThat(call(limiter, "10.0.0.1")).isTrue();
    }
}
