# Requetes PromQL (etape 8)

Les requetes du lab utilisent `http_request_duration_seconds` et `http_requests_total`, deux metriques qu'aucune de mes trois API n'expose. Voici les noms reels :

| App | Compteur de requetes | Histogramme de latence | Autres |
|---|---|---|---|
| Spring (Micrometer) | `http_server_requests_seconds_count` (labels `uri`, `status`, `method`, `exception`, `application`) | `http_server_requests_seconds_bucket` (percentiles-histogram active) | `jvm_memory_used_bytes`, `process_cpu_usage`, `hikaricp_*` |
| Node (prom-client) | `nodejs_http_requests_total` (labels `method`, `route`, `status`) | `nodejs_http_request_duration_seconds_bucket` | `nodejs_eventloop_lag_seconds`, `process_cpu_seconds_total`, `nodejs_heap_size_used_bytes`, `nodejs_sql_query_duration_seconds_*` (exercice 1) |
| Laravel (promphp + APCu) | `laravel_http_requests_total` (labels `method`, `route`, `status`) | `laravel_http_request_duration_seconds_bucket` | `laravel_sql_query_duration_seconds_*` (label `operation`), `laravel_phpfpm_*` |

## Requetes par app

```promql
# debit par route (req/s) : requete du lab, corrigee
sum(rate(nodejs_http_requests_total[1m])) by (route)

# heap JVM
jvm_memory_used_bytes{application="spring-backend-api",area="heap"}

# latence moyenne = rate(somme) / rate(nombre)
rate(http_server_requests_seconds_sum{uri="/api/products"}[5m]) / rate(http_server_requests_seconds_count{uri="/api/products"}[5m])
sum(rate(nodejs_http_request_duration_seconds_sum[5m])) / sum(rate(nodejs_http_request_duration_seconds_count[5m]))
sum(rate(laravel_http_request_duration_seconds_sum[5m])) / sum(rate(laravel_http_request_duration_seconds_count[5m]))

# p95 avec histogram_quantile (il faut garder le label le dans le sum by)
histogram_quantile(0.95, sum by (le) (rate(http_server_requests_seconds_bucket{uri!~"/actuator.*"}[5m])))
histogram_quantile(0.95, sum by (le) (rate(nodejs_http_request_duration_seconds_bucket[5m])))
histogram_quantile(0.95, sum by (le) (rate(laravel_http_request_duration_seconds_bucket[5m])))

# increase() : nombre de requetes sur 10 minutes (et non un debit par seconde)
increase(nodejs_http_requests_total{route="/api/products"}[10m])

# cumul par code HTTP (requete du lab pour les erreurs)
sum by (status) (nodejs_http_requests_total)

# temps SQL moyen par type de requete (Laravel, DB::listen)
sum by (operation) (rate(laravel_sql_query_duration_seconds_sum[5m])) / sum by (operation) (rate(laravel_sql_query_duration_seconds_count[5m]))
```

Rappels :

- `rate(x[5m])` : vitesse moyenne par seconde d'un compteur sur 5 minutes, gere les remises a zero (redemarrage d'un conteneur).
- `increase(x[10m])` : meme calcul multiplie par la duree, donc un nombre d'evenements.
- `histogram_quantile(q, ...)` : estime un quantile a partir des buckets ; le resultat est interpole dans le bucket, donc approximatif, et plafonne au plus grand bucket fini (5 s chez moi pour Node et Laravel).

## Regles d'enregistrement unifiees

Fichier `observability/prometheus/rules/recording.yml`. Les trois API ont des noms de metriques differents ; les regles les ramenent a des noms communs avec un label `app` (`spring`, `node`, `laravel`). Un seul panneau du dashboard "Observabilité - Overview" et une seule alerte `HighErrorRate` couvrent ainsi les trois.

| Regle | Contenu |
|---|---|
| `app:http_requests:rate1m`, `app:http_requests:rate5m` | debit hors endpoints techniques (actuator, /metrics, health) |
| `app:http_errors_5xx:rate5m` | reponses 5xx par seconde (`or vector(0)` pour avoir 0 et pas "pas de donnee") |
| `app:http_error_ratio:rate5m` | part de 5xx (0 a 1), base de `HighErrorRate` |
| `app:http_request_duration_seconds:p95` | p95 calcule sur chaque histogramme |

## Sortie reelle

Les requetes ci-dessus ont ete executees contre le Prometheus de la stack avec `scripts/run-queries.sh`. La sortie complete est dans [evidence/promql-output.txt](evidence/promql-output.txt) ; un extrait est recopie ci-dessous.
