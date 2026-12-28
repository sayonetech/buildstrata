package com.example.app.health

import org.assertj.core.api.Assertions.assertThat
import org.assertj.core.api.Assertions.entry
import org.junit.jupiter.api.Test
import org.springframework.http.HttpStatus
import java.time.Duration
import java.util.concurrent.CountDownLatch
import java.util.concurrent.atomic.AtomicInteger

class HealthControllerTest {
    private class Check(
        override val name: String,
        private val failure: Exception? = null,
    ) : ReadinessCheck {
        override fun check() {
            if (failure != null) {
                throw failure
            }
        }
    }

    @Test
    fun `ready when every check passes`() {
        val response = HealthController(listOf(Check("database"))).readyz()

        assertThat(response.statusCode).isEqualTo(HttpStatus.OK)
        assertThat(response.body).isEqualTo(HealthController.Readiness("ok", mapOf("database" to "ok")))
    }

    @Test
    fun `unavailable with the reason of each failed check`() {
        val controller =
            HealthController(
                listOf(
                    Check("database"),
                    Check("migrations", CheckFailed("2 pending")),
                    Check("cache", IllegalStateException("connection refused: secret-host:6379")),
                ),
            )

        val response = controller.readyz()

        assertThat(response.statusCode).isEqualTo(HttpStatus.SERVICE_UNAVAILABLE)
        assertThat(response.body?.status).isEqualTo("unavailable")
        // a known reason is shown; anything else only says "error", so no host or message leaks
        assertThat(response.body?.checks)
            .containsExactly(entry("database", "ok"), entry("migrations", "2 pending"), entry("cache", "error"))
    }

    @Test
    fun `a check that hangs is a timeout within the deadline`() {
        val release = CountDownLatch(1)
        val started = AtomicInteger()
        val hangs =
            object : ReadinessCheck {
                override val name = "database"

                override fun check() {
                    started.incrementAndGet()
                    release.await() // a paused database: no answer
                }
            }
        val controller = HealthController(listOf(hangs, Check("cache")), Duration.ofMillis(200))
        try {
            val begin = System.nanoTime()
            val first = controller.readyz()
            val second = controller.readyz()

            // one deadline for every check together, so two calls take about two deadlines
            assertThat(Duration.ofNanos(System.nanoTime() - begin)).isLessThan(Duration.ofSeconds(2))
            assertThat(first.statusCode).isEqualTo(HttpStatus.SERVICE_UNAVAILABLE)
            assertThat(first.body?.checks).containsExactly(entry("database", "timeout"), entry("cache", "ok"))
            assertThat(second.body?.checks).containsEntry("database", "timeout")
            // the second call waited on the check still running instead of starting another
            assertThat(started).hasValue(1)
        } finally {
            release.countDown()
            controller.destroy()
        }
    }
}
