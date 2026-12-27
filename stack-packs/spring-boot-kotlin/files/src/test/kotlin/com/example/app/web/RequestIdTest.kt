package com.example.app.web

import com.example.app.AppTest
import org.assertj.core.api.Assertions.assertThat
import org.junit.jupiter.api.Test
import org.springframework.beans.factory.annotation.Autowired
import org.springframework.test.web.servlet.assertj.MockMvcTester
import java.util.UUID

@AppTest
class RequestIdTest(
    @Autowired private val mvc: MockMvcTester,
) {
    private fun idFor(given: String?): String? {
        var request = mvc.get().uri("/healthz")
        if (given != null) {
            request = request.header(RequestIdFilter.HEADER, given)
        }
        return request.exchange().response.getHeader(RequestIdFilter.HEADER)
    }

    @Test
    fun `keeps the caller's id`() {
        assertThat(idFor("edge-1234")).isEqualTo("edge-1234")
    }

    @Test
    fun `makes one when there is none`() {
        assertThat(UUID.fromString(idFor(null))).isNotNull()
    }

    @Test
    fun `replaces one that is not an id`() {
        assertThat(UUID.fromString(idFor("<script>alert(1)</script>"))).isNotNull()
    }
}
