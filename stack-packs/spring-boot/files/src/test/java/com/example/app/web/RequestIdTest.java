package com.example.app.web;

import static org.assertj.core.api.Assertions.assertThat;

import com.example.app.AppTest;
import java.util.UUID;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.test.web.servlet.assertj.MockMvcTester;

@AppTest
class RequestIdTest {

    @Autowired
    private MockMvcTester mvc;

    private String idFor(String given) {
        var request = mvc.get().uri("/healthz");
        if (given != null) {
            request = request.header(RequestIdFilter.HEADER, given);
        }
        return request.exchange().getResponse().getHeader(RequestIdFilter.HEADER);
    }

    @Test
    void keepsTheCallersId() {
        assertThat(idFor("edge-1234")).isEqualTo("edge-1234");
    }

    @Test
    void makesOneWhenThereIsNone() {
        assertThat(UUID.fromString(idFor(null))).isNotNull();
    }

    @Test
    void replacesOneThatIsNotAnId() {
        String id = idFor("<script>alert(1)</script>");
        assertThat(UUID.fromString(id)).isNotNull();
    }
}
