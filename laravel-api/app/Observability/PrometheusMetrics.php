<?php

namespace App\Observability;

use Prometheus\CollectorRegistry;
use Prometheus\RenderTextFormat;
use Prometheus\Storage\APCng;
use Prometheus\Storage\InMemory;

// Lab 14 : metriques Prometheus avec promphp/prometheus_client_php.
// PHP-FPM lance plusieurs workers qui ne partagent pas leur memoire : le stockage
// InMemory perdrait les compteurs entre deux requetes. APCu est partage entre les
// workers d'un meme conteneur (Redis serait l'alternative a plusieurs conteneurs).
class PrometheusMetrics
{
    private CollectorRegistry $registry;

    public function __construct(?string $storage = null)
    {
        $storage ??= (string) config('services.prometheus_storage', 'apcu');
        $useApcu = $storage === 'apcu' && function_exists('apcu_enabled') && apcu_enabled();
        $this->registry = new CollectorRegistry($useApcu ? new APCng : new InMemory, false);
    }

    public function registry(): CollectorRegistry
    {
        return $this->registry;
    }

    public function observeRequest(string $method, string $route, int $status, float $seconds): void
    {
        $labels = [$method, $route, (string) $status];
        $this->registry
            ->getOrRegisterCounter('laravel', 'http_requests_total', 'Nombre de requetes HTTP traitees', ['method', 'route', 'status'])
            ->inc($labels);
        $this->registry
            ->getOrRegisterHistogram('laravel', 'http_request_duration_seconds', 'Duree des requetes HTTP en secondes',
                ['method', 'route', 'status'], [0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5])
            ->observe($seconds, $labels);
    }

    // operation = select, insert, update, delete ou other (faible cardinalite, jamais le SQL brut)
    public function observeQuery(string $operation, float $seconds): void
    {
        $this->registry
            ->getOrRegisterHistogram('laravel', 'sql_query_duration_seconds', 'Duree des requetes SQL en secondes',
                ['operation'], [0.0005, 0.001, 0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1])
            ->observe($seconds, [$operation]);
    }

    // jauges PHP-FPM lues sur la page de statut (pm.status_path), au moment du scrape
    public function collectFpmStatus(): void
    {
        $url = (string) config('services.fpm_status_url', '');
        if ($url === '') {
            return;
        }
        $json = @file_get_contents($url, false, stream_context_create(['http' => ['timeout' => 1]]));
        $status = $json ? json_decode($json, true) : null;
        $up = is_array($status) ? 1 : 0;
        $this->registry->getOrRegisterGauge('laravel', 'phpfpm_up', 'Page de statut PHP-FPM lisible')->set($up);
        if (! $up) {
            return;
        }
        $gauges = [
            'active processes' => ['phpfpm_active_processes', 'Workers PHP-FPM occupes'],
            'idle processes' => ['phpfpm_idle_processes', 'Workers PHP-FPM libres'],
            'total processes' => ['phpfpm_total_processes', 'Workers PHP-FPM au total'],
            'listen queue' => ['phpfpm_listen_queue', 'Requetes en attente d un worker'],
            'max children reached' => ['phpfpm_max_children_reached', 'Nombre de fois ou pm.max_children a ete atteint'],
            'accepted conn' => ['phpfpm_accepted_connections', 'Connexions acceptees depuis le demarrage'],
            'slow requests' => ['phpfpm_slow_requests', 'Requetes lentes'],
        ];
        foreach ($gauges as $key => [$name, $help]) {
            if (isset($status[$key])) {
                $this->registry->getOrRegisterGauge('laravel', $name, $help)->set((float) $status[$key]);
            }
        }
    }

    public function render(): string
    {
        return (new RenderTextFormat)->render($this->registry->getMetricFamilySamples());
    }

    public static function contentType(): string
    {
        return RenderTextFormat::MIME_TYPE;
    }

    // utilise par les tests pour repartir de zero
    public function wipe(): void
    {
        $this->registry->wipeStorage();
    }
}
