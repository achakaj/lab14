package com.example.product.web;

import io.swagger.v3.oas.annotations.Hidden;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import java.util.Map;

// Lab 14, scenario "erreur 500" : vraie NullPointerException.
// Le bean n'existe que si app.debug-endpoints.enabled=true (ENABLE_DEBUG_ENDPOINTS).
// Ne JAMAIS l'activer en production. La route reste aussi derriere la cle API.
@RestController
@RequestMapping("/api/debug")
@ConditionalOnProperty(name = "app.debug-endpoints.enabled", havingValue = "true")
@Hidden
public class DebugController {

    @GetMapping("/npe")
    public Map<String, Object> npe() {
        Map<String, Object> config = null;
        // NullPointerException volontaire, non geree : Spring renvoie 500
        return Map.of("size", config.size());
    }
}
