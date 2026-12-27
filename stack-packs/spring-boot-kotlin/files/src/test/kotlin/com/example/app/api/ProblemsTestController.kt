package com.example.app.api

import io.swagger.v3.oas.annotations.Hidden
import jakarta.validation.Valid
import jakarta.validation.constraints.NotBlank
import org.springframework.http.HttpStatus
import org.springframework.web.bind.annotation.GetMapping
import org.springframework.web.bind.annotation.PostMapping
import org.springframework.web.bind.annotation.RequestBody
import org.springframework.web.bind.annotation.RequestMapping
import org.springframework.web.bind.annotation.RestController
import org.springframework.web.server.ResponseStatusException

/** Fails on purpose, for ProblemDetailsTest. Test code only, and hidden from the API description. */
@Hidden
@RestController
@RequestMapping("/test-problems")
class ProblemsTestController {
    data class Thing(
        @field:NotBlank val name: String,
    )

    @GetMapping("/missing")
    fun missing(): Thing = throw ResponseStatusException(HttpStatus.NOT_FOUND, "No such thing.")

    @PostMapping("/things")
    fun create(
        @Valid @RequestBody thing: Thing,
    ): Thing = thing

    @GetMapping("/boom")
    fun boom(): Thing = throw IllegalStateException("database password is hunter2")
}
