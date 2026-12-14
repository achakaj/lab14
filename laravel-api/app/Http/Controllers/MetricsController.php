<?php

namespace App\Http\Controllers;

use App\Observability\PrometheusMetrics;
use Illuminate\Http\Request;
use Illuminate\Http\Response;

// GET /metrics : hors cle API et hors groupe web (Prometheus n'a ni JWT ni cle).
// Si METRICS_TOKEN est defini, Authorization: Bearer <jeton> est exige.
class MetricsController
{
    public function __invoke(Request $request, PrometheusMetrics $metrics): Response
    {
        $expected = (string) config('services.metrics_token', '');
        if ($expected !== '' && ! hash_equals($expected, (string) $request->bearerToken())) {
            return response('Unauthorized', 401);
        }

        $metrics->collectFpmStatus();

        // text/plain; version=0.0.4 (format texte Prometheus)
        return response($metrics->render(), 200, ['Content-Type' => PrometheusMetrics::contentType()]);
    }
}
