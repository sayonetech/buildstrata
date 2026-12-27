package com.example.app.web

import com.example.app.AppTest
import org.assertj.core.api.Assertions.assertThat
import org.junit.jupiter.api.Test
import org.springframework.beans.factory.annotation.Autowired
import org.springframework.http.HttpHeaders
import org.springframework.http.HttpStatus
import org.springframework.test.web.servlet.assertj.MockMvcTester
import org.springframework.test.web.servlet.assertj.MvcTestResult

/** The test profile allows http://localhost:5173 (src/test/resources/application-test.properties). */
@AppTest
class CorsTest(
    @Autowired private val mvc: MockMvcTester,
) {
    private fun preflight(origin: String): MvcTestResult =
        mvc
            .options()
            .uri("/api/v1/test-problems/things")
            .header(HttpHeaders.ORIGIN, origin)
            .header(HttpHeaders.ACCESS_CONTROL_REQUEST_METHOD, "POST")
            .exchange()

    @Test
    fun `allows a listed origin`() {
        val result = preflight("http://localhost:5173")

        assertThat(result).hasStatusOk()
        assertThat(result.response.getHeader(HttpHeaders.ACCESS_CONTROL_ALLOW_ORIGIN)).isEqualTo("http://localhost:5173")
    }

    @Test
    fun `refuses any other origin`() {
        val result = preflight("https://elsewhere.example")

        assertThat(result).hasStatus(HttpStatus.FORBIDDEN)
        assertThat(result.response.getHeader(HttpHeaders.ACCESS_CONTROL_ALLOW_ORIGIN)).isNull()
    }
}
