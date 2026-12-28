package com.example.app.api;

import io.swagger.v3.oas.annotations.Hidden;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RestController;

/** An API endpoint added the documented way (a controller in this package), for RateLimitTest. Test code only. */
@Hidden
@RestController
class PingTestController {

    record Pong(String status) {}

    @GetMapping("/test-ping")
    Pong ping() {
        return new Pong("ok");
    }
}
