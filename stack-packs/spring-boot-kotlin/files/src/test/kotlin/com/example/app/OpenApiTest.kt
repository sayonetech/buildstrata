package com.example.app

import org.assertj.core.api.Assertions.assertThat
import org.junit.jupiter.api.Test
import org.springframework.beans.factory.annotation.Autowired
import org.springframework.http.MediaType
import org.springframework.test.web.servlet.assertj.MockMvcTester
import java.nio.charset.StandardCharsets
import java.nio.file.Files
import java.nio.file.Path

/**
 * The API description builds, and openapi.yaml (the copy in git that reviewers and clients read) matches it. After
 * changing the API, write the new copy with `./mvnw test -Dtest=OpenApiTest -Dopenapi.update=true`; the first run
 * writes it too.
 */
@AppTest
class OpenApiTest(
    @Autowired private val mvc: MockMvcTester,
) {
    @Test
    fun `the description is OpenAPI 3_1`() {
        val result = mvc.get().uri("/api/v1/schema").exchange()

        assertThat(result)
            .hasStatusOk()
            .bodyJson()
            .extractingPath("$.openapi")
            .asString()
            .startsWith("3.1.")
        assertThat(result).bodyJson().extractingPath("$.paths['/healthz']").isNotNull()
    }

    @Test
    fun `openapi_yaml is current`() {
        val served =
            mvc
                .get()
                .uri("/api/v1/schema.yaml")
                .exchange()
                .response
                .getContentAsString(StandardCharsets.UTF_8)
        if (java.lang.Boolean.getBoolean("openapi.update") || !Files.exists(COPY)) {
            Files.writeString(COPY, served)
        }
        assertThat(Files.readString(COPY))
            .`as`("openapi.yaml is out of date: run ./mvnw test -Dtest=OpenApiTest -Dopenapi.update=true")
            .isEqualTo(served)
    }

    @Test
    fun `the docs page is served`() {
        assertThat(mvc.get().uri("/api/v1/docs").exchange())
            .hasStatusOk()
            .hasContentTypeCompatibleWith(MediaType.TEXT_HTML)
    }

    private companion object {
        private val COPY = Path.of("openapi.yaml")
    }
}
