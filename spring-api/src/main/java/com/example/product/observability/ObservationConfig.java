package com.example.product.observability;

import io.micrometer.observation.ObservationPredicate;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.http.server.observation.ServerRequestObservationContext;

// Pas de trace (ni de metrique http.server.requests) pour le scrape Prometheus et le healthcheck :
// sinon Tempo se remplit de traces /actuator/prometheus toutes les 10 secondes.
@Configuration
public class ObservationConfig {

    @Bean
    ObservationPredicate ignoreTechnicalEndpoints() {
        return (name, context) -> {
            if (context instanceof ServerRequestObservationContext serverContext) {
                String uri = serverContext.getCarrier().getRequestURI();
                return !(uri.startsWith("/actuator") || uri.equals("/health"));
            }
            return true;
        };
    }
}
