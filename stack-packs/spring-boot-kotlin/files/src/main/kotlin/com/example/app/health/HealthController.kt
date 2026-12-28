package com.example.app.health

import io.swagger.v3.oas.annotations.responses.ApiResponse
import org.slf4j.LoggerFactory
import org.springframework.beans.factory.DisposableBean
import org.springframework.beans.factory.annotation.Autowired
import org.springframework.http.HttpStatus
import org.springframework.http.MediaType
import org.springframework.http.ResponseEntity
import org.springframework.web.bind.annotation.GetMapping
import org.springframework.web.bind.annotation.RestController
import java.time.Duration
import java.util.concurrent.ConcurrentHashMap
import java.util.concurrent.ExecutorService
import java.util.concurrent.Executors
import java.util.concurrent.Future
import java.util.concurrent.TimeUnit
import java.util.concurrent.TimeoutException

/**
 * The probes. GET /healthz answers while the process does (liveness; the Docker image's HEALTHCHECK). GET /readyz
 * also runs every [ReadinessCheck] and answers 503 when one fails (readiness: send traffic or not).
 *
 * The checks run side by side, with one deadline for all of them together (3 seconds): a check still running then is
 * reported as "timeout", so a database that hangs gives 503 in that time instead of no answer. A check still running
 * from an earlier call is waited on again, not started again, so a probe every few seconds never piles up threads.
 */
@RestController
class HealthController internal constructor(
    checks: List<ReadinessCheck>,
    private val deadline: Duration,
) : DisposableBean {
    @Autowired
    constructor(checks: List<ReadinessCheck>) : this(checks, DEADLINE)

    private val checks = checks.toList()
    private val pool: ExecutorService =
        Executors.newCachedThreadPool(
            Thread
                .ofPlatform()
                .daemon()
                .name("readyz-", 0)
                .factory(),
        )
    private val running = ConcurrentHashMap<String, Future<String>>()

    /** The liveness answer. */
    data class Status(
        val status: String,
    )

    /** The readiness answer: "ok" or "unavailable", and each check's "ok", "timeout" or reason. */
    data class Readiness(
        val status: String,
        val checks: Map<String, String>,
    )

    @GetMapping(path = ["/healthz"], produces = [MediaType.APPLICATION_JSON_VALUE])
    fun healthz() = Status("ok")

    @GetMapping(path = ["/readyz"], produces = [MediaType.APPLICATION_JSON_VALUE])
    @ApiResponse(responseCode = "200", description = "Every check passed")
    @ApiResponse(responseCode = "503", description = "A check failed or took too long")
    fun readyz(): ResponseEntity<Readiness> {
        val started = checks.associate { it.name to start(it) }
        val end = System.nanoTime() + deadline.toNanos() // for all the checks together
        val results = started.mapValues { (name, future) -> await(name, future, end) }
        val ready = results.values.all { it == "ok" }
        return ResponseEntity
            .status(if (ready) HttpStatus.OK else HttpStatus.SERVICE_UNAVAILABLE)
            .body(Readiness(if (ready) "ok" else "unavailable", results))
    }

    override fun destroy() {
        pool.shutdownNow()
    }

    private fun start(check: ReadinessCheck): Future<String> =
        running.compute(check.name) { _, future ->
            if (future == null || future.isDone) pool.submit<String> { run(check) } else future
        }!!

    private fun await(
        name: String,
        future: Future<String>,
        end: Long,
    ): String =
        try {
            future.get(maxOf(0L, end - System.nanoTime()), TimeUnit.NANOSECONDS)
        } catch (e: TimeoutException) {
            LOG.warn("readiness check {} took over {}", name, deadline)
            "timeout"
        } catch (e: InterruptedException) {
            Thread.currentThread().interrupt()
            "error"
        } catch (e: Exception) {
            LOG.warn("readiness check {} failed", name, e)
            "error"
        }

    private fun run(check: ReadinessCheck): String =
        try {
            check.check()
            "ok"
        } catch (e: CheckFailed) {
            e.message ?: "failed"
        } catch (e: Exception) {
            LOG.warn("readiness check {} failed", check.name, e)
            "error"
        }

    internal companion object {
        val DEADLINE: Duration = Duration.ofSeconds(3)
        private val LOG = LoggerFactory.getLogger(HealthController::class.java)
    }
}
