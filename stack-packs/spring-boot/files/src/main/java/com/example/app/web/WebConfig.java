package com.example.app.web;

import com.example.app.AppApplication;
import java.util.Arrays;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.context.annotation.Configuration;
import org.springframework.web.method.HandlerTypePredicate;
import org.springframework.web.servlet.config.annotation.CorsRegistry;
import org.springframework.web.servlet.config.annotation.InterceptorRegistry;
import org.springframework.web.servlet.config.annotation.PathMatchConfigurer;
import org.springframework.web.servlet.config.annotation.WebMvcConfigurer;

/**
 * The API's place and rules: every controller in the {@code api} package is served under /api/v1, and /api/** gets
 * the rate limit and CORS for the origins in CORS_ORIGINS (comma-separated; empty, the same origin only).
 */
@Configuration
public class WebConfig implements WebMvcConfigurer {

    public static final String API_PREFIX = "/api/v1";
    public static final String API_PACKAGE = AppApplication.class.getPackageName() + ".api";

    private final String[] corsOrigins;
    private final RateLimitInterceptor rateLimit;

    public WebConfig(@Value("${CORS_ORIGINS:}") String corsOrigins, RateLimitInterceptor rateLimit) {
        this.corsOrigins = Arrays.stream(corsOrigins.split(","))
                .map(String::strip)
                .filter(origin -> !origin.isEmpty())
                .toArray(String[]::new);
        this.rateLimit = rateLimit;
    }

    @Override
    public void configurePathMatch(PathMatchConfigurer configurer) {
        configurer.addPathPrefix(API_PREFIX, HandlerTypePredicate.forBasePackage(API_PACKAGE));
    }

    @Override
    public void addCorsMappings(CorsRegistry registry) {
        if (corsOrigins.length > 0) {
            registry.addMapping("/api/**")
                    .allowedOrigins(corsOrigins)
                    .allowedMethods("GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS")
                    .exposedHeaders(RequestIdFilter.HEADER);
        }
    }

    @Override
    public void addInterceptors(InterceptorRegistry registry) {
        registry.addInterceptor(rateLimit).addPathPatterns("/api/**");
    }
}
