package com.example.app.web;

import static org.assertj.core.api.Assertions.assertThat;

import com.example.app.AppTest;
import java.time.LocalTime;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.http.HttpHeaders;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.test.context.TestPropertySource;
import org.springframework.test.web.servlet.assertj.MockMvcTester;
import org.springframework.test.web.servlet.assertj.MvcTestResult;

/**
 * The rate limit through the real wiring (WebConfig): one API request a minute, sent through MockMvc to a controller
 * in the api package (api/PingTestController). The probes are never counted.
 */
@AppTest
@TestPropertySource(properties = "RATE_LIMIT_PER_MINUTE=1")
class RateLimitTest {

    @Autowired
    private MockMvcTester mvc;

    @Autowired
    private RateLimitInterceptor rateLimit;

    @BeforeEach
    void startOfAMinute() throws InterruptedException {
        // the counts start again each minute: keep both requests in one minute
        while (LocalTime.now().getSecond() >= 55) {
            Thread.sleep(500);
        }
        rateLimit.reset();
    }

    @Test
    void theSecondApiRequestInAMinuteIsRefused() {
        assertThat(mvc.get().uri("/api/v1/test-ping").exchange()).hasStatusOk();

        MvcTestResult second = mvc.get().uri("/api/v1/test-ping").exchange();

        assertThat(second)
                .hasStatus(HttpStatus.TOO_MANY_REQUESTS)
                .hasContentTypeCompatibleWith(MediaType.APPLICATION_PROBLEM_JSON);
        assertThat(second.getResponse().getHeader(HttpHeaders.RETRY_AFTER)).isNotBlank();
    }

    @Test
    void theProbesAreNeverLimited() {
        mvc.get().uri("/api/v1/test-ping").exchange(); // the client has used its one request

        for (int i = 0; i < 3; i++) {
            assertThat(mvc.get().uri("/healthz").exchange()).hasStatusOk();
            assertThat(mvc.get().uri("/readyz").exchange()).hasStatusOk();
        }
    }
}
