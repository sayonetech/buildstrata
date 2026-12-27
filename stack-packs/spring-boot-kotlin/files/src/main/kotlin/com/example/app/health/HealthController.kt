package com.example.app.health

import io.swagger.v3.oas.annotations.responses.ApiResponse
import org.slf4j.LoggerFactory
import org.springframework.http.HttpStatus
import org.springframework.http.MediaType
import org.springframework.http.ResponseEntity
import org.springframework.web.bind.annotation.GetMapping
import org.springframework.web.bind.annotation.RestController

/**
 * The probes. GET /healthz answers while the process does (liveness; the Docker image's HEALTHCHECK). GET /readyz
 * also runs every [ReadinessCheck] and answers 503 when one fails (readiness: send traffic or not).
 */
@RestController
class HealthController(
    checks: List<ReadinessCheck>,
) {
    private val checks = checks.toList()

    /** The liveness answer. */
    data class Status(
        val status: String,
    )

    /** The readiness answer: "ok" or "unavailable", and each check's "ok" or reason. */
    data class Readiness(
        val status: String,
        val checks: Map<String, String>,
    )

    @GetMapping(path = ["/healthz"], produces = [MediaType.APPLICATION_JSON_VALUE])
    fun healthz() = Status("ok")

    @GetMapping(path = ["/readyz"], produces = [MediaType.APPLICATION_JSON_VALUE])
    @ApiResponse(responseCode = "200", description = "Every check passed")
    @ApiResponse(responseCode = "503", description = "A check failed")
    fun readyz(): ResponseEntity<Readiness> {
        val results = checks.associate { it.name to run(it) }
        val ready = results.values.all { it == "ok" }
        return ResponseEntity
            .status(if (ready) HttpStatus.OK else HttpStatus.SERVICE_UNAVAILABLE)
            .body(Readiness(if (ready) "ok" else "unavailable", results))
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

    private companion object {
        private val LOG = LoggerFactory.getLogger(HealthController::class.java)
    }
}
