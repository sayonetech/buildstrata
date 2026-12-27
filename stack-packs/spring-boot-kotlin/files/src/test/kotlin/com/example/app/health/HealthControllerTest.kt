package com.example.app.health

import org.assertj.core.api.Assertions.assertThat
import org.assertj.core.api.Assertions.entry
import org.junit.jupiter.api.Test
import org.springframework.http.HttpStatus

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
}
