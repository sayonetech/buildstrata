package com.example.app.web

import com.example.app.AppTest
import org.assertj.core.api.Assertions.assertThat
import org.junit.jupiter.api.Test
import org.springframework.beans.factory.annotation.Autowired
import org.springframework.http.HttpStatus
import org.springframework.http.MediaType
import org.springframework.test.web.servlet.assertj.MockMvcTester
import org.springframework.test.web.servlet.assertj.MvcTestResult

@AppTest
class ProblemDetailsTest(
    @Autowired private val mvc: MockMvcTester,
) {
    private fun assertProblem(
        result: MvcTestResult,
        status: HttpStatus,
        code: String,
    ) {
        assertThat(result).hasStatus(status).hasContentTypeCompatibleWith(MediaType.APPLICATION_PROBLEM_JSON)
        assertThat(result)
            .bodyJson()
            .extractingPath("$.status")
            .asNumber()
            .isEqualTo(status.value())
        assertThat(result).bodyJson().extractingPath("$.code").isEqualTo(code)
        assertThat(result)
            .bodyJson()
            .extractingPath("$.request_id")
            .isEqualTo(result.response.getHeader(RequestIdFilter.HEADER))
    }

    @Test
    fun `not found is a problem`() {
        val result = mvc.get().uri("/api/v1/test-problems/missing").exchange()

        assertProblem(result, HttpStatus.NOT_FOUND, "not_found")
        assertThat(result).bodyJson().extractingPath("$.detail").isEqualTo("No such thing.")
        assertThat(result).bodyJson().extractingPath("$.instance").isEqualTo("/api/v1/test-problems/missing")
    }

    @Test
    fun `an unknown path is not found`() {
        assertProblem(mvc.get().uri("/api/v1/nothing-here").exchange(), HttpStatus.NOT_FOUND, "not_found")
    }

    @Test
    fun `unreadable JSON is a bad request`() {
        val result =
            mvc
                .post()
                .uri("/api/v1/test-problems/things")
                .contentType(MediaType.APPLICATION_JSON)
                .content("{not json")
                .exchange()

        assertProblem(result, HttpStatus.BAD_REQUEST, "bad_request")
    }

    @Test
    fun `invalid fields are listed`() {
        val result =
            mvc
                .post()
                .uri("/api/v1/test-problems/things")
                .contentType(MediaType.APPLICATION_JSON)
                .content("""{"name":""}""")
                .exchange()

        assertProblem(result, HttpStatus.UNPROCESSABLE_CONTENT, "invalid")
        assertThat(result)
            .bodyJson()
            .extractingPath("$.errors.name")
            .asArray()
            .hasSize(1)
    }

    @Test
    fun `an unexpected error hides its message`() {
        val result = mvc.get().uri("/api/v1/test-problems/boom").exchange()

        assertProblem(result, HttpStatus.INTERNAL_SERVER_ERROR, "server_error")
        assertThat(result.response.contentAsString).doesNotContain("hunter2")
    }
}
