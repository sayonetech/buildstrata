package com.example.app.health;

import static org.assertj.core.api.Assertions.assertThat;

import java.util.List;
import java.util.Map;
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
}
