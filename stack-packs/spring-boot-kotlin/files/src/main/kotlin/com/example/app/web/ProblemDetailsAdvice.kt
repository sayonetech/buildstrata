package com.example.app.web

import io.sentry.Sentry
import org.slf4j.LoggerFactory
import org.springframework.http.HttpHeaders
import org.springframework.http.HttpStatus
import org.springframework.http.HttpStatusCode
import org.springframework.http.ProblemDetail
import org.springframework.http.ResponseEntity
import org.springframework.web.bind.MethodArgumentNotValidException
import org.springframework.web.bind.annotation.ExceptionHandler
import org.springframework.web.bind.annotation.RestControllerAdvice
import org.springframework.web.context.request.ServletWebRequest
import org.springframework.web.context.request.WebRequest
import org.springframework.web.servlet.mvc.method.annotation.ResponseEntityExceptionHandler
import java.net.URI

/**
 * Every error is an RFC 9457 problem (application/problem+json) with two more fields: `code`, a stable word a client
 * can branch on, and `request_id`. Throw `ResponseStatusException` (or an `ErrorResponseException`) with the status
 * and a detail; a failed `@Valid` body is 422 with `errors` per field; anything unexpected is a 500 that hides its
 * message, logged and sent to Sentry.
 */
@RestControllerAdvice
class ProblemDetailsAdvice : ResponseEntityExceptionHandler() {
    @ExceptionHandler(Exception::class)
    fun handleUnexpected(
        ex: Exception,
        request: WebRequest,
    ): ResponseEntity<Any>? {
        LOG.error("unhandled error", ex)
        Sentry.captureException(ex)
        val body =
            ProblemDetail.forStatusAndDetail(
                HttpStatus.INTERNAL_SERVER_ERROR,
                "The server failed. The request id finds the cause in the logs.",
            )
        return handleExceptionInternal(ex, body, HttpHeaders(), HttpStatus.INTERNAL_SERVER_ERROR, request)
    }

    override fun handleMethodArgumentNotValid(
        ex: MethodArgumentNotValidException,
        headers: HttpHeaders,
        status: HttpStatusCode,
        request: WebRequest,
    ): ResponseEntity<Any>? {
        val errors = ex.bindingResult.fieldErrors.groupBy({ it.field }, { it.defaultMessage })
        val body = ProblemDetail.forStatusAndDetail(HttpStatus.UNPROCESSABLE_CONTENT, "Some fields are not valid.")
        body.setProperty("errors", errors)
        return handleExceptionInternal(ex, body, headers, HttpStatus.UNPROCESSABLE_CONTENT, request)
    }

    override fun handleExceptionInternal(
        ex: Exception,
        body: Any?,
        headers: HttpHeaders,
        statusCode: HttpStatusCode,
        request: WebRequest,
    ): ResponseEntity<Any>? {
        val response = super.handleExceptionInternal(ex, body, headers, statusCode, request)
        val problem = response?.body as? ProblemDetail ?: return response
        val code = response.statusCode.value()
        problem.setProperty("code", CODES[code] ?: if (code >= 500) "server_error" else "error")
        if (request is ServletWebRequest) {
            problem.instance = URI.create(request.request.requestURI)
            problem.setProperty(RequestIdFilter.KEY, request.request.getAttribute(RequestIdFilter.KEY))
        }
        return response
    }

    private companion object {
        private val LOG = LoggerFactory.getLogger(ProblemDetailsAdvice::class.java)

        private val CODES =
            mapOf(
                400 to "bad_request",
                401 to "unauthorized",
                403 to "forbidden",
                404 to "not_found",
                405 to "method_not_allowed",
                406 to "not_acceptable",
                409 to "conflict",
                415 to "unsupported_media_type",
                422 to "invalid",
                429 to "rate_limited",
                500 to "server_error",
                503 to "unavailable",
            )
    }
}
