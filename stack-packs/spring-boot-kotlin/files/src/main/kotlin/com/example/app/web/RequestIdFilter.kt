package com.example.app.web

import jakarta.servlet.FilterChain
import jakarta.servlet.http.HttpServletRequest
import jakarta.servlet.http.HttpServletResponse
import org.slf4j.MDC
import org.springframework.core.Ordered
import org.springframework.core.annotation.Order
import org.springframework.stereotype.Component
import org.springframework.web.filter.OncePerRequestFilter
import java.util.UUID

/**
 * One id per request: the caller's X-Request-Id when it looks like an id, else a new UUID. It goes back in the
 * response header, into every log line of the request (MDC key `request_id`) and into error responses.
 */
@Component
@Order(Ordered.HIGHEST_PRECEDENCE)
class RequestIdFilter : OncePerRequestFilter() {
    override fun doFilterInternal(
        request: HttpServletRequest,
        response: HttpServletResponse,
        chain: FilterChain,
    ) {
        val given = request.getHeader(HEADER)
        val id = if (given != null && VALID.matches(given)) given else UUID.randomUUID().toString()
        request.setAttribute(KEY, id)
        response.setHeader(HEADER, id)
        MDC.put(KEY, id)
        try {
            chain.doFilter(request, response)
        } finally {
            MDC.remove(KEY)
        }
    }

    companion object {
        const val HEADER = "X-Request-Id"
        const val KEY = "request_id"
        private val VALID = Regex("[A-Za-z0-9._:@-]{1,128}")
    }
}
