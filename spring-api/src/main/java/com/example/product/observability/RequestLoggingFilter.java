package com.example.product.observability;

import jakarta.servlet.FilterChain;
import jakarta.servlet.ServletException;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.slf4j.event.Level;
import org.springframework.core.Ordered;
import org.springframework.core.annotation.Order;
import org.springframework.stereotype.Component;
import org.springframework.web.filter.OncePerRequestFilter;
import org.springframework.web.servlet.HandlerMapping;

import java.io.IOException;

// Lab 14 : une ligne de log JSON par requete, ecrite a la fin (statut et duree connus).
// Les champs sont ajoutes en key-values SLF4J : le format ECS de Spring Boot les sort en JSON,
// avec traceId/spanId du MDC (Micrometer Tracing). Pas d'IP, pas d'en-tetes, pas de corps.
@Component
@Order(Ordered.HIGHEST_PRECEDENCE + 10)
public class RequestLoggingFilter extends OncePerRequestFilter {

    private static final Logger log = LoggerFactory.getLogger("http.request");

    @Override
    protected boolean shouldNotFilter(HttpServletRequest request) {
        String uri = request.getRequestURI();
        // ni le scrape Prometheus ni le healthcheck Docker (trop de bruit)
        return uri.startsWith("/actuator") || uri.equals("/health");
    }

    @Override
    protected void doFilterInternal(HttpServletRequest request, HttpServletResponse response, FilterChain chain)
            throws ServletException, IOException {
        long start = System.nanoTime();
        Throwable failure = null;
        try {
            chain.doFilter(request, response);
        } catch (IOException | ServletException | RuntimeException ex) {
            failure = ex;
            throw ex;
        } finally {
            // une exception non geree remonte jusqu'a Tomcat qui repondra 500
            int status = failure != null ? 500 : response.getStatus();
            Object pattern = request.getAttribute(HandlerMapping.BEST_MATCHING_PATTERN_ATTRIBUTE);
            double durationMs = Math.round((System.nanoTime() - start) / 10_000.0) / 100.0;
            Level level = status >= 500 ? Level.ERROR : status >= 400 ? Level.WARN : Level.INFO;
            var event = log.atLevel(level)
                    .addKeyValue("method", request.getMethod())
                    .addKeyValue("route", pattern != null ? pattern.toString() : "unmatched")
                    .addKeyValue("path", request.getRequestURI())
                    .addKeyValue("status", status)
                    .addKeyValue("duration_ms", durationMs);
            if (failure != null) {
                event = event.addKeyValue("exception", failure.getClass().getSimpleName());
            }
            event.log("request");
        }
    }
}
