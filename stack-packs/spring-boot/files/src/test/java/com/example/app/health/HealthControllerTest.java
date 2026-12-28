package com.example.app.health;

import static org.assertj.core.api.Assertions.assertThat;

import java.time.Duration;
import java.util.List;
import java.util.Map;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.atomic.AtomicInteger;
import org.junit.jupiter.api.Test;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;

class HealthControllerTest {

    private record Check(String name, Exception failure) implements ReadinessCheck {
        @Override
        public void check() throws Exception {
            if (failure != null) {
                throw failure;
            }
        }
    }

    @Test
    void readyWhenEveryCheckPasses() {
        ResponseEntity<HealthController.Readiness> response =
                new HealthController(List.of(new Check("database", null))).readyz();

        assertThat(response.getStatusCode()).isEqualTo(HttpStatus.OK);
        assertThat(response.getBody()).isEqualTo(new HealthController.Readiness("ok", Map.of("database", "ok")));
    }

    @Test
    void unavailableWithTheReasonOfEachFailedCheck() {
        HealthController controller = new HealthController(List.of(
                new Check("database", null),
                new Check("migrations", new CheckFailed("2 pending")),
                new Check("cache", new IllegalStateException("connection refused: secret-host:6379"))));

        ResponseEntity<HealthController.Readiness> response = controller.readyz();

        assertThat(response.getStatusCode()).isEqualTo(HttpStatus.SERVICE_UNAVAILABLE);
        assertThat(response.getBody().status()).isEqualTo("unavailable");
        // a known reason is shown; anything else only says "error", so no host or message leaks
        assertThat(response.getBody().checks())
                .containsExactly(
                        Map.entry("database", "ok"), Map.entry("migrations", "2 pending"), Map.entry("cache", "error"));
    }

    @Test
    void aCheckThatHangsIsATimeoutWithinTheDeadline() throws Exception {
        CountDownLatch release = new CountDownLatch(1);
        AtomicInteger started = new AtomicInteger();
        ReadinessCheck hangs = new ReadinessCheck() {
            @Override
            public String name() {
                return "database";
            }

            @Override
            public void check() throws Exception {
                started.incrementAndGet();
                release.await(); // a paused database: no answer
            }
        };
        HealthController controller =
                new HealthController(List.of(hangs, new Check("cache", null)), Duration.ofMillis(200));
        try {
            long begin = System.nanoTime();
            ResponseEntity<HealthController.Readiness> first = controller.readyz();
            ResponseEntity<HealthController.Readiness> second = controller.readyz();

            // one deadline for every check together, so two calls take about two deadlines
            assertThat(Duration.ofNanos(System.nanoTime() - begin)).isLessThan(Duration.ofSeconds(2));
            assertThat(first.getStatusCode()).isEqualTo(HttpStatus.SERVICE_UNAVAILABLE);
            assertThat(first.getBody().checks())
                    .containsExactly(Map.entry("database", "timeout"), Map.entry("cache", "ok"));
            assertThat(second.getBody().checks()).containsEntry("database", "timeout");
            // the second call waited on the check still running instead of starting another
            assertThat(started).hasValue(1);
        } finally {
            release.countDown();
            controller.destroy();
        }
    }
}
