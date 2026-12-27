package com.example.app.web

import com.example.app.AppApplication
import org.springframework.beans.factory.annotation.Value
import org.springframework.context.annotation.Configuration
import org.springframework.web.method.HandlerTypePredicate
import org.springframework.web.servlet.config.annotation.CorsRegistry
import org.springframework.web.servlet.config.annotation.InterceptorRegistry
import org.springframework.web.servlet.config.annotation.PathMatchConfigurer
import org.springframework.web.servlet.config.annotation.WebMvcConfigurer

/**
 * The API's place and rules: every controller in the `api` package is served under /api/v1, and every path under /api
 * gets the rate limit and CORS for the origins in CORS_ORIGINS (comma-separated; empty, the same origin only).
 */
@Configuration
class WebConfig(
    @Value("\${CORS_ORIGINS:}") corsOrigins: String,
    private val rateLimit: RateLimitInterceptor,
) : WebMvcConfigurer {
    private val corsOrigins = corsOrigins.split(",").map { it.trim() }.filter { it.isNotEmpty() }

    override fun configurePathMatch(configurer: PathMatchConfigurer) {
        configurer.addPathPrefix(API_PREFIX, HandlerTypePredicate.forBasePackage(API_PACKAGE))
    }

    override fun addCorsMappings(registry: CorsRegistry) {
        if (corsOrigins.isNotEmpty()) {
            registry
                .addMapping("/api/**")
                .allowedOrigins(*corsOrigins.toTypedArray())
                .allowedMethods("GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS")
                .exposedHeaders(RequestIdFilter.HEADER)
        }
    }

    override fun addInterceptors(registry: InterceptorRegistry) {
        registry.addInterceptor(rateLimit).addPathPatterns("/api/**")
    }

    companion object {
        const val API_PREFIX = "/api/v1"
        val API_PACKAGE = AppApplication::class.java.packageName + ".api"
    }
}
