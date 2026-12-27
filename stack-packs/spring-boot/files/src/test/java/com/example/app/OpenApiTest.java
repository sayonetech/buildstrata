package com.example.app;

import static org.assertj.core.api.Assertions.assertThat;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.http.MediaType;
import org.springframework.test.web.servlet.assertj.MockMvcTester;
import org.springframework.test.web.servlet.assertj.MvcTestResult;

/**
 * The API description builds, and openapi.yaml (the copy in git that reviewers and clients read) matches it. After
 * changing the API, write the new copy with `./mvnw test -Dtest=OpenApiTest -Dopenapi.update=true`; the first run
 * writes it too.
 */
@AppTest
class OpenApiTest {

    private static final Path COPY = Path.of("openapi.yaml");

    @Autowired
    private MockMvcTester mvc;

    @Test
    void theDescriptionIsOpenApi31() {
        MvcTestResult result = mvc.get().uri("/api/v1/schema").exchange();

        assertThat(result)
                .hasStatusOk()
                .bodyJson()
                .extractingPath("$.openapi")
                .asString()
                .startsWith("3.1.");
        assertThat(result).bodyJson().extractingPath("$.paths['/healthz']").isNotNull();
    }

    @Test
    void openapiYamlIsCurrent() throws IOException {
        String served = mvc.get()
                .uri("/api/v1/schema.yaml")
                .exchange()
                .getResponse()
                .getContentAsString(StandardCharsets.UTF_8);
        if (Boolean.getBoolean("openapi.update") || !Files.exists(COPY)) {
            Files.writeString(COPY, served);
        }
        assertThat(Files.readString(COPY))
                .as("openapi.yaml is out of date: run ./mvnw test -Dtest=OpenApiTest -Dopenapi.update=true")
                .isEqualTo(served);
    }

    @Test
    void theDocsPageIsServed() {
        assertThat(mvc.get().uri("/api/v1/docs").exchange())
                .hasStatusOk()
                .hasContentTypeCompatibleWith(MediaType.TEXT_HTML);
    }
}
