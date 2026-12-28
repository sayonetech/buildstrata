package com.example.app.web

import com.example.app.AppTest
import org.assertj.core.api.Assertions.assertThat
import org.junit.jupiter.api.BeforeEach
import org.junit.jupiter.api.Test
import org.springframework.beans.factory.annotation.Autowired
import org.springframework.http.HttpHeaders
import org.springframework.http.HttpStatus
import org.springframework.http.MediaType
import org.springframework.test.context.TestPropertySource
import org.springframework.test.web.servlet.assertj.MockMvcTester
import java.time.LocalTime

/**
 * The rate limit through the real wiring (WebConfig): one API request a minute, sent through MockMvc to a controller
 * in the api package (api/PingTestController). The probes are never counted.
 */
@AppTest
@TestPropertySource(properties = ["RATE_LIMIT_PER_MINUTE=1"])
class RateLimitTest(
    @Autowired private val mvc: MockMvcTester,
    @Autowired private val rateLimit: RateLimitInterceptor,
) {
    @BeforeEach
    fun `start of a minute`() {
        // the counts start again each minute: keep both requests in one minute
        while (LocalTime.now().second >= 55) {
            Thread.sleep(500)
        }
        rateLimit.reset()
    }

    @Test
    fun `the second API request in a minute is refused`() {
        assertThat(mvc.get().uri("/api/v1/test-ping").exchange()).hasStatusOk()

        val second = mvc.get().uri("/api/v1/test-ping").exchange()

        assertThat(second)
            .hasStatus(HttpStatus.TOO_MANY_REQUESTS)
            .hasContentTypeCompatibleWith(MediaType.APPLICATION_PROBLEM_JSON)
        assertThat(second.response.getHeader(HttpHeaders.RETRY_AFTER)).isNotBlank()
    }

    @Test
    fun `the probes are never limited`() {
        mvc.get().uri("/api/v1/test-ping").exchange() // the client has used its one request

        repeat(3) {
            assertThat(mvc.get().uri("/healthz").exchange()).hasStatusOk()
            assertThat(mvc.get().uri("/readyz").exchange()).hasStatusOk()
        }
    }
}
