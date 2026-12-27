package com.example.app.web

import org.assertj.core.api.Assertions.assertThat
import org.assertj.core.api.Assertions.assertThatThrownBy
import org.junit.jupiter.api.Test
import org.springframework.http.HttpHeaders
import org.springframework.mock.web.MockHttpServletRequest
import org.springframework.mock.web.MockHttpServletResponse
import org.springframework.web.ErrorResponseException
import java.time.Clock
import java.time.Instant
import java.time.ZoneId
import java.time.ZoneOffset

class RateLimitInterceptorTest {
    /** A clock the test moves. */
    private class TestClock : Clock() {
        var now: Instant = Instant.parse("2026-01-01T10:00:15Z")

        override fun getZone(): ZoneId = ZoneOffset.UTC

        override fun withZone(zone: ZoneId): Clock = this

        override fun instant(): Instant = now
    }

    private fun call(
        limiter: RateLimitInterceptor,
        address: String,
        forwardedFor: String? = null,
    ): Boolean {
        val request = MockHttpServletRequest("GET", "/api/v1/things")
        request.remoteAddr = address
        if (forwardedFor != null) {
            request.addHeader("X-Forwarded-For", forwardedFor)
        }
        return limiter.preHandle(request, MockHttpServletResponse(), Any())
    }

    @Test
    fun `a spoofed X-Forwarded-For does not change the key`() {
        val limiter = RateLimitInterceptor(2, TestClock())

        // an untrusted caller sends a new X-Forwarded-For each time: it is still counted by its own address
        assertThat(call(limiter, "203.0.113.5", "1.1.1.1")).isTrue()
        assertThat(call(limiter, "203.0.113.5", "2.2.2.2")).isTrue()
        assertThatThrownBy { call(limiter, "203.0.113.5", "3.3.3.3") }.isInstanceOf(ErrorResponseException::class.java)
    }

    @Test
    fun `refuses past the limit until the next minute`() {
        val clock = TestClock()
        val limiter = RateLimitInterceptor(2, clock)

        assertThat(call(limiter, "10.0.0.1")).isTrue()
        assertThat(call(limiter, "10.0.0.1")).isTrue()
        assertThat(call(limiter, "10.0.0.2")).isTrue() // each address has its own count
        assertThatThrownBy { call(limiter, "10.0.0.1") }
            .isInstanceOfSatisfying(ErrorResponseException::class.java) { e ->
                assertThat(e.statusCode.value()).isEqualTo(429)
                assertThat(e.headers.getFirst(HttpHeaders.RETRY_AFTER)).isEqualTo("45")
            }

        clock.now = clock.now.plusSeconds(60)
        assertThat(call(limiter, "10.0.0.1")).isTrue()
    }
}
