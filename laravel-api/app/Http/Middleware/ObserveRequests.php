<?php

namespace App\Http\Middleware;

use App\Observability\PrometheusMetrics;
use Closure;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\Log;
use Illuminate\Support\Str;
use Symfony\Component\HttpFoundation\Response;

// Lab 14 : middleware global (enregistre dans bootstrap/app.php, Laravel 12 n'a plus de Kernel.php).
// Pour chaque requete : compteur + histogramme Prometheus, puis une ligne de log JSON
// ecrite APRES la reponse (statut et duree connus). Pas d'IP, pas de corps, pas d'en-tetes.
class ObserveRequests
{
    public function __construct(private PrometheusMetrics $metrics) {}

    public function handle(Request $request, Closure $next): Response
    {
        $start = hrtime(true);
        $response = $next($request);

        // le scrape Prometheus lui-meme n'est pas compte
        if ($request->is('metrics')) {
            return $response;
        }

        $seconds = (hrtime(true) - $start) / 1e9;
        $status = $response->getStatusCode();
        // motif de la route (/api/products/{product}) et jamais l'URL brute avec l'id
        $uri = $request->route()?->uri();
        $route = $uri !== null ? '/'.ltrim($uri, '/') : 'unmatched';

        $this->metrics->observeRequest($request->getMethod(), $route, $status, $seconds);

        // pas de log pour le healthcheck Docker (une requete toutes les 10 s, sans interet)
        if ($request->is('health')) {
            return $response;
        }

        $requestId = $request->header('X-Request-Id') ?: (string) Str::uuid();
        $response->headers->set('X-Request-Id', $requestId);
        $context = [
            'method' => $request->getMethod(),
            'route' => $route,
            'path' => '/'.ltrim($request->path(), '/'),
            'status' => $status,
            'duration_ms' => round($seconds * 1000, 2),
            'request_id' => $requestId,
        ];
        match (true) {
            $status >= 500 => Log::error('request', $context),
            $status >= 400 => Log::warning('request', $context),
            default => Log::info('request', $context),
        };

        return $response;
    }
}
