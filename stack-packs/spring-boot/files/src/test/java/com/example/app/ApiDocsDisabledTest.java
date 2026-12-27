package com.example.app;

import static org.assertj.core.api.Assertions.assertThat;

import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.http.HttpStatus;
import org.springframework.test.context.TestPropertySource;
import org.springframework.test.web.servlet.assertj.MockMvcTester;

/** On a server the description and its page are off unless API_DOCS_ENABLED=true. */
@AppTest
@TestPropertySource(properties = "API_DOCS_ENABLED=false")
class ApiDocsDisabledTest {

    @Autowired
    private MockMvcTester mvc;

    @Test
    void neitherIsServed() {
        assertThat(mvc.get().uri("/api/v1/schema").exchange()).hasStatus(HttpStatus.NOT_FOUND);
        assertThat(mvc.get().uri("/api/v1/docs").exchange()).hasStatus(HttpStatus.NOT_FOUND);
    }
}
