#!/usr/bin/env bash
# Verifie que toute la stack est prete : conteneurs, cibles Prometheus, datasources Grafana, Loki, Tempo.
# Sortie enregistree dans docs/evidence/00-check-stack.txt
. "$(dirname "$0")/lib.sh"
OUT="$EVIDENCE_DIR/00-check-stack.txt"

{
  step "Verification de la stack ($(now_utc))"
  step "Conteneurs (docker compose ps)"
  docker compose -f "$ROOT_DIR/docker-compose.yml" ps --format "table {{.Name}}\t{{.Status}}\t{{.Ports}}"

  step "Cibles Prometheus (up)"
  obs query 'up'

  step "Endpoints de metriques des trois API (via le port publie en 127.0.0.1)"
  for url in "http://127.0.0.1:${SPRING_HOST_PORT:-8080}/actuator/prometheus" \
             "http://127.0.0.1:${NODE_HOST_PORT:-3001}/metrics" \
             "http://127.0.0.1:${LARAVEL_HOST_PORT:-8000}/metrics"; do
    code=$(curl -s -o /dev/null -w '%{http_code} %{content_type}' "$url")
    info "$url -> $code"
  done
  info "Spring : $(curl -s "http://127.0.0.1:${SPRING_HOST_PORT:-8080}/actuator/prometheus" | grep -E '^(jvm_memory_used_bytes\{area="heap"|http_server_requests_seconds_count)' | head -2 | tr '\n' ' ')"

  step "Sante des datasources Grafana (API)"
  for uid in prometheus loki tempo; do
    res=$(curl -s -u "$GF_SECURITY_ADMIN_USER:$GF_SECURITY_ADMIN_PASSWORD" "http://127.0.0.1:${GRAFANA_HOST_PORT:-3000}/api/datasources/uid/$uid/health")
    info "$uid : $res"
  done

  step "Dashboards provisionnes"
  curl -s -u "$GF_SECURITY_ADMIN_USER:$GF_SECURITY_ADMIN_PASSWORD" "http://127.0.0.1:${GRAFANA_HOST_PORT:-3000}/api/search?type=dash-db" \
    | "$PY" -c "import sys,json; [print('  -', d['folderTitle'], '/', d['title'], '(uid', d['uid'] + ')') for d in json.load(sys.stdin)]"

  step "Labels Loki (compose_service)"
  curl -s "http://127.0.0.1:${LOKI_HOST_PORT:-3100}/loki/api/v1/label/compose_service/values"; echo

  step "Tempo pret"
  curl -s "http://127.0.0.1:${TEMPO_HOST_PORT:-3200}/ready"; echo

  step "Alertmanager"
  curl -s "http://127.0.0.1:${ALERTMANAGER_HOST_PORT:-9093}/api/v2/status" | "$PY" -c "import sys,json; d=json.load(sys.stdin); print('  cluster:', d['cluster']['status'], '- version', d['versionInfo']['version'])"
} 2>&1 | tee "$OUT"
echo "Resultat enregistre dans docs/evidence/00-check-stack.txt"
