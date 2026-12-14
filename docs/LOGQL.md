# Requetes LogQL (etape 15)

## Labels disponibles

Alloy (`observability/alloy/config.alloy`) cree les labels suivants pour chaque conteneur du projet compose `lab14` :

| Label | Exemple | Origine |
|---|---|---|
| `container_name` | `nodejs-backend` | nom du conteneur Docker (sans le `/`) |
| `compose_service` | `spring-backend` | label `com.docker.compose.service` |
| `compose_project` | `lab14` | label `com.docker.compose.project` |
| `level` | `info`, `warn`, `warning`, `error` | extrait de la ligne JSON (`level` pour Node et Laravel, `log.level` pour Spring ECS), a faible cardinalite |

Tout le reste (status, route, duree, trace_id...) reste dans la ligne JSON et se lit avec `| json`. Mettre `status` ou `route` en label multiplierait les flux Loki (cardinalite), c'est justement ce qu'il faut eviter.

## Formats des lignes

- Node (pino) : `{"level":"error","time":"...","service":"nodejs-backend","trace_id":"...","msg":"request","method":"GET","route":"/api/debug/error","path":"/api/debug/error","status":500,"duration_ms":10.21,"request_id":"..."}`
- Laravel (Monolog, formateur `App\Logging\JsonLineFormatter`) : `{"@timestamp":"...","level":"error","service":"laravel-backend","message":"request","method":"GET","route":"/api/debug/error","status":500,"duration_ms":3.48,"request_id":"..."}`
- Spring (format ECS de Spring Boot 3.5) : `{"@timestamp":"...","log":{"level":"WARN","logger":"http.request"},"service":{"name":"product-api-spring"},"message":"request","traceId":"...","spanId":"...","method":"GET","route":"/api/products/{id}","status":404,"duration_ms":12.3}`. Avec `| json`, les champs imbriques deviennent `log_level`, `service_name`.

## Requetes

```logql
# tous les logs de l'API Node
{container_name="nodejs-backend"}

# erreurs 500 : le lab ecrit |= status=500, qui ne correspond a rien dans une ligne JSON
# (le texte reel est "status":500). Avec le parseur json :
{compose_service="nodejs-backend"} | json | status="500"
{compose_service="laravel-backend"} | json | status="500"
{compose_service="spring-backend"} | json | status="500"

# filtre de texte simple (plus rapide, sans parsing) : attention, "500" peut aussi
# apparaitre dans une duree ou un id, d'ou l'interet du parseur json
{compose_service="spring-backend"} |= "500"
{compose_service="spring-backend"} |= "NullPointerException"

# requetes lentes
{compose_service="nodejs-backend"} | json | duration_ms > 100

# volume de logs par conteneur (metrique calculee depuis les logs)
sum by (container_name) (count_over_time({compose_service=~"spring-backend|nodejs-backend|laravel-backend"}[1m]))

# erreurs 500 par service sur 5 min, utilise dans le panneau de correlation
sum by (compose_service) (count_over_time({compose_service=~"spring-backend|nodejs-backend|laravel-backend"} |= "\"status\":500" [5m]))
```

## Correlation metriques et logs

Le dashboard "Observabilité - Overview" contient le panneau "Correlation metriques / logs : erreurs 5xx" (datasource Mixed) : la courbe Prometheus `app:http_errors_5xx:rate5m * 60` et la courbe Loki `count_over_time(... |= "\"status\":500" [1m])` sur le meme axe. Pendant le scenario 2 les deux montent en meme temps. Depuis un log Node ou Spring, le champ derive `TraceID` de la datasource Loki ouvre la trace correspondante dans Tempo ; depuis une trace Tempo, "Related logs" revient aux logs (requete `|= "<trace id>"`).

## Sortie reelle

Executees contre le Loki de la stack avec `scripts/run-queries.sh` ; sortie complete dans [evidence/logql-output.txt](evidence/logql-output.txt). Extrait ci-dessous.
