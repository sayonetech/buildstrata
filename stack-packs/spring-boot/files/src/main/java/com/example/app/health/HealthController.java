package com.example.app.health;

import io.swagger.v3.oas.annotations.responses.ApiResponse;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RestController;

/**
 * The probes. GET /healthz answers while the process does (liveness; the Docker image's HEALTHCHECK). GET /readyz
 * also runs every {@link ReadinessCheck} and answers 503 when one fails (readiness: send traffic or not).
 */
@RestController
public class HealthController {

    private static final Logger LOG = LoggerFactory.getLogger(HealthController.class);

    private final List<ReadinessCheck> checks;

    public HealthController(List<ReadinessCheck> checks) {
        this.checks = List.copyOf(checks);
    }

    /** The liveness answer. */
    public record Status(String status) {}

    /** The readiness answer: "ok" or "unavailable", and each check's "ok" or reason. */
    public record Readiness(String status, Map<String, String> checks) {}

    @GetMapping(path = "/healthz", produces = MediaType.APPLICATION_JSON_VALUE)
    public Status healthz() {
        return new Status("ok");
    }

    @GetMapping(path = "/readyz", produces = MediaType.APPLICATION_JSON_VALUE)
    @ApiResponse(responseCode = "200", description = "Every check passed")
    @ApiResponse(responseCode = "503", description = "A check failed")
    public ResponseEntity<Readiness> readyz() {
        Map<String, String> results = new LinkedHashMap<>();
        for (ReadinessCheck check : checks) {
            results.put(check.name(), run(check));
        }
        boolean ready = results.values().stream().allMatch("ok"::equals);
        return ResponseEntity.status(ready ? HttpStatus.OK : HttpStatus.SERVICE_UNAVAILABLE)
                .body(new Readiness(ready ? "ok" : "unavailable", results));
    }

    private static String run(ReadinessCheck check) {
        try {
            check.check();
            return "ok";
        } catch (CheckFailed e) {
            return e.getMessage();
        } catch (Exception e) {
            LOG.warn("readiness check {} failed", check.name(), e);
            return "error";
        }
    }
}
