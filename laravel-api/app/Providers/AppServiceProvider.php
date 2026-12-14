<?php

namespace App\Providers;

use App\Observability\PrometheusMetrics;
use Illuminate\Database\Events\QueryExecuted;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\ServiceProvider;

class AppServiceProvider extends ServiceProvider
{
    public function register(): void
    {
        // une seule instance par requete (le stockage APCu, lui, est partage entre workers)
        $this->app->singleton(PrometheusMetrics::class);
    }

    public function boot(): void
    {
        // lab 14 (etape 12) : duree de chaque requete SQL, par type d'operation
        DB::listen(function (QueryExecuted $query) {
            $verb = strtolower(strtok(ltrim($query->sql), " \n\t(") ?: 'other');
            $operation = in_array($verb, ['select', 'insert', 'update', 'delete'], true) ? $verb : 'other';
            // $query->time est en millisecondes
            $this->app->make(PrometheusMetrics::class)->observeQuery($operation, $query->time / 1000);
        });
    }
}
