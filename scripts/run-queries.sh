#!/usr/bin/env bash
# Execute les requetes PromQL et LogQL de docs/PROMQL.md et docs/LOGQL.md contre la stack
# et enregistre la sortie reelle dans docs/evidence/promql-output.txt et logql-output.txt
. "$(dirname "$0")/lib.sh"

PROMQL=(
  'sum(rate(nodejs_http_requests_total[1m])) by (route)'
  'jvm_memory_used_bytes{application="spring-backend-api",area="heap"}'
  'rate(http_server_requests_seconds_sum{uri="/api/products"}[5m]) / rate(http_server_requests_seconds_count{uri="/api/products"}[5m])'
  'sum(rate(nodejs_http_request_duration_seconds_sum[5m])) / sum(rate(nodejs_http_request_duration_seconds_count[5m]))'
  'sum(rate(laravel_http_request_duration_seconds_sum[5m])) / sum(rate(laravel_http_request_duration_seconds_count[5m]))'
  'histogram_quantile(0.95, sum by (le) (rate(http_server_requests_seconds_bucket{uri!~"/actuator.*"}[5m])))'
  'histogram_quantile(0.95, sum by (le) (rate(nodejs_http_request_duration_seconds_bucket[5m])))'
  'histogram_quantile(0.95, sum by (le) (rate(laravel_http_request_duration_seconds_bucket[5m])))'
  'increase(nodejs_http_requests_total{route="/api/products"}[10m])'
  'sum by (status) (nodejs_http_requests_total)'
  'nodejs_eventloop_lag_seconds'
  'sum by (operation) (rate(laravel_sql_query_duration_seconds_sum[5m])) / sum by (operation) (rate(laravel_sql_query_duration_seconds_count[5m]))'
  'app:http_requests:rate5m'
  'app:http_errors_5xx:rate5m'
  'app:http_request_duration_seconds:p95'
  'app:http_error_ratio:rate5m'
  'max by (name) (container_memory_working_set_bytes{name=~"spring-backend|nodejs-backend|laravel-backend"}) / on (name) max by (name) (container_spec_memory_limit_bytes{name=~"spring-backend|nodejs-backend|laravel-backend"})'
)
LOGQL=(
  '{container_name="nodejs-backend"}'
  '{compose_service="nodejs-backend"} | json | status="500"'
  '{compose_service="laravel-backend"} | json | status="500"'
  '{compose_service="spring-backend"} | json | status="500"'
  '{compose_service="spring-backend"} |= "500"'
  '{compose_service="spring-backend"} |= "NullPointerException"'
  '{compose_service="nodejs-backend"} | json | duration_ms > 100'
  'sum by (container_name) (count_over_time({compose_service=~"spring-backend|nodejs-backend|laravel-backend"}[1m]))'
  'sum by (compose_service) (count_over_time({compose_service=~"spring-backend|nodejs-backend|laravel-backend"} |= "\"status\":500" [5m]))'
)

{
  echo "Sortie reelle des requetes PromQL ($(now_utc))"
  for q in "${PROMQL[@]}"; do printf '\n$ %s\n' "$q"; obs query "$q"; done
} > "$EVIDENCE_DIR/promql-output.txt" 2>&1
{
  echo "Sortie reelle des requetes LogQL, ${MINUTES:-30} dernieres minutes, 3 lignes max ($(now_utc))"
  for q in "${LOGQL[@]}"; do printf '\n$ %s\n' "$q"; obs loki "$q" "${MINUTES:-30}" 3 | cut -c1-600; done
} > "$EVIDENCE_DIR/logql-output.txt" 2>&1
echo "docs/evidence/promql-output.txt et logql-output.txt ecrits"
