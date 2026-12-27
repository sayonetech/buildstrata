package com.example.app.api;

import io.swagger.v3.oas.annotations.Hidden;
import jakarta.validation.Valid;
import jakarta.validation.constraints.NotBlank;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.server.ResponseStatusException;

/** Fails on purpose, for ProblemDetailsTest. Test code only, and hidden from the API description. */
@Hidden
@RestController
@RequestMapping("/test-problems")
class ProblemsTestController {

    record Thing(@NotBlank String name) {}

    @GetMapping("/missing")
    Thing missing() {
        throw new ResponseStatusException(HttpStatus.NOT_FOUND, "No such thing.");
    }

    @PostMapping("/things")
    Thing create(@Valid @RequestBody Thing thing) {
        return thing;
    }

    @GetMapping("/boom")
    Thing boom() {
        throw new IllegalStateException("database password is hunter2");
    }
}
