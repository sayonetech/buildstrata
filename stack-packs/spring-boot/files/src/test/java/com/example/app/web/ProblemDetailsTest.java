package com.example.app.web;

import static org.assertj.core.api.Assertions.assertThat;

import com.example.app.AppTest;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.test.web.servlet.assertj.MockMvcTester;
import org.springframework.test.web.servlet.assertj.MvcTestResult;

@AppTest
class ProblemDetailsTest {

    @Autowired
    private MockMvcTester mvc;

    private static void assertProblem(MvcTestResult result, HttpStatus status, String code) {
        assertThat(result).hasStatus(status).hasContentTypeCompatibleWith(MediaType.APPLICATION_PROBLEM_JSON);
        assertThat(result).bodyJson().extractingPath("$.status").asNumber().isEqualTo(status.value());
        assertThat(result).bodyJson().extractingPath("$.code").isEqualTo(code);
        assertThat(result)
                .bodyJson()
                .extractingPath("$.request_id")
                .isEqualTo(result.getResponse().getHeader(RequestIdFilter.HEADER));
    }

    @Test
    void notFoundIsAProblem() {
        MvcTestResult result = mvc.get().uri("/api/v1/test-problems/missing").exchange();

        assertProblem(result, HttpStatus.NOT_FOUND, "not_found");
        assertThat(result).bodyJson().extractingPath("$.detail").isEqualTo("No such thing.");
        assertThat(result).bodyJson().extractingPath("$.instance").isEqualTo("/api/v1/test-problems/missing");
    }

    @Test
    void anUnknownPathIsNotFound() {
        assertProblem(mvc.get().uri("/api/v1/nothing-here").exchange(), HttpStatus.NOT_FOUND, "not_found");
    }

    @Test
    void unreadableJsonIsABadRequest() {
        MvcTestResult result = mvc.post()
                .uri("/api/v1/test-problems/things")
                .contentType(MediaType.APPLICATION_JSON)
                .content("{not json")
                .exchange();

        assertProblem(result, HttpStatus.BAD_REQUEST, "bad_request");
    }

    @Test
    void invalidFieldsAreListed() {
        MvcTestResult result = mvc.post()
                .uri("/api/v1/test-problems/things")
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"name\":\"\"}")
                .exchange();

        assertProblem(result, HttpStatus.UNPROCESSABLE_CONTENT, "invalid");
        assertThat(result).bodyJson().extractingPath("$.errors.name").asArray().hasSize(1);
    }

    @Test
    void anUnexpectedErrorHidesItsMessage() throws Exception {
        MvcTestResult result = mvc.get().uri("/api/v1/test-problems/boom").exchange();

        assertProblem(result, HttpStatus.INTERNAL_SERVER_ERROR, "server_error");
        assertThat(result.getResponse().getContentAsString()).doesNotContain("hunter2");
    }
}
