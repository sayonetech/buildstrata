package com.example.app.health;

import io.swagger.v3.oas.annotations.responses.ApiResponse;
import java.time.Duration;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.TimeoutException;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.DisposableBean;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RestController;

/**
 * The probes. GET /healthz answers while the process does (liveness; the Docker image's HEALTHCHECK). GET /readyz
 * also runs every {@link ReadinessCheck} and answers 503 when one fails (readiness: send traffic or not).
 *
 * <p>The checks run side by side, with one deadline for all of them together (3 seconds): a check still running then
 * is reported as "timeout", so a database that hangs gives 503 in that time instead of no answer. A check still
 * running from an earlier call is waited on again, not started again, so a probe every few seconds never piles up
 * threads.
 */
@RestController
public class HealthController implements DisposableBean {

    private static final Logger LOG = LoggerFactory.getLogger(HealthController.class);
    static final Duration DEADLINE = Duration.ofSeconds(3);

    private final List<ReadinessCheck> checks;
    private final Duration deadline;
    private final ExecutorService pool = Executors.newCachedThreadPool(
            Thread.ofPlatform().daemon().name("readyz-", 0).factory());
    private final Map<String, Future<String>> running = new ConcurrentHashMap<>();

    @Autowired
    public HealthController(List<ReadinessCheck> checks) {
        this(checks, DEADLINE);
    }

    HealthController(List<ReadinessCheck> checks, Duration deadline) {
        this.checks = List.copyOf(checks);
        this.deadline = deadline;
    }

    /** The liveness answer. */
    public record Status(String status) {}

    /** The readiness answer: "ok" or "unavailable", and each check's "ok", "timeout" or reason. */
    public record Readiness(String status, Map<String, String> checks) {}

    @GetMapping(path = "/healthz", produces = MediaType.APPLICATION_JSON_VALUE)
    public Status healthz() {
        return new Status("ok");
    }

    @GetMapping(path = "/readyz", produces = MediaType.APPLICATION_JSON_VALUE)
    @ApiResponse(responseCode = "200", description = "Every check passed")
    @ApiResponse(responseCode = "503", description = "A check failed or took too long")
    public ResponseEntity<Readiness> readyz() {
        Map<String, Future<String>> started = new LinkedHashMap<>();
        for (ReadinessCheck check : checks) {
            started.put(check.name(), start(check));
        }
        long end = System.nanoTime() + deadline.toNanos(); // for all the checks together
        Map<String, String> results = new LinkedHashMap<>();
        started.forEach((name, future) -> results.put(name, await(name, future, end)));
        boolean ready = results.values().stream().allMatch("ok"::equals);
        return ResponseEntity.status(ready ? HttpStatus.OK : HttpStatus.SERVICE_UNAVAILABLE)
                .body(new Readiness(ready ? "ok" : "unavailable", results));
    }

    @Override
    public void destroy() {
        pool.shutdownNow();
    }

    private Future<String> start(ReadinessCheck check) {
        return running.compute(
                check.name(),
                (name, future) -> future == null || future.isDone() ? pool.submit(() -> run(check)) : future);
    }

    private String await(String name, Future<String> future, long end) {
        try {
            return future.get(Math.max(0, end - System.nanoTime()), TimeUnit.NANOSECONDS);
        } catch (TimeoutException e) {
            LOG.warn("readiness check {} took over {}", name, deadline);
            return "timeout";
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
            return "error";
        } catch (Exception e) {
            LOG.warn("readiness check {} failed", name, e);
            return "error";
        }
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
