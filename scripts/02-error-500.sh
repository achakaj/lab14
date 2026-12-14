#!/usr/bin/env bash
# Scenario 2 : erreurs 500 volontaires (endpoints de debug) sur les trois API, avec du trafic normal.
# 6 req/s normales + 1 req/s en erreur par API (environ 14 % de 5xx, seuil 5 %, for: 5m).
# A regarder : Loki (logs d'erreur immediats), Prometheus > Alerts (pending puis firing),
# Alertmanager (http://127.0.0.1:9093) et le webhook (http://127.0.0.1:5001).
. "$(dirname "$0")/lib.sh"
OUT="$EVIDENCE_DIR/02-error-500.txt"
DURATION="${DURATION:-8m}"

step "Scenario 2 : erreurs 500 + trafic normal pendant $DURATION ($(now_utc))" | tee "$OUT"
k6_run error-mix.js -e DURATION="$DURATION" --name lab14-k6-errors > "$EVIDENCE_DIR/02-k6-summary.txt" 2>&1 &
K6_PID=$!

sleep 30
{
  step "Logs d'erreur dans Loki (30 s apres le debut)"
  info 'Node : {compose_service="nodejs-backend"} | json | status="500"'
  obs loki '{compose_service="nodejs-backend"} | json | status="500"' 2 2
  info 'Laravel : {compose_service="laravel-backend"} | json | status="500"'
  obs loki '{compose_service="laravel-backend"} | json | status="500"' 2 2
  info 'Spring : {compose_service="spring-backend"} |= "NullPointerException"'
  obs loki '{compose_service="spring-backend"} |= "NullPointerException"' 2 1 | cut -c1-400
  step "Prometheus : 5xx par seconde et part d'erreurs"
  obs query 'app:http_errors_5xx:rate5m'
  obs query 'app:http_error_ratio:rate5m'
} 2>&1 | tee -a "$OUT"

step "Attente de HighErrorRate en firing (for: 5m)" | tee -a "$OUT"
wait_alert HighErrorRate firing 600 | tee -a "$OUT"
sleep 40   # le temps qu'Alertmanager groupe et notifie le webhook (group_wait 10 s)
{
  step "HighErrorRate en firing ($(now_utc))"
  info "Part d'erreurs au moment du declenchement :"
  obs query 'app:http_error_ratio:rate5m'
  step "Alertes Prometheus"; obs alerts
  step "Alertes Alertmanager"; obs am-alerts
  step "Notifications recues par le webhook"; obs webhook
} 2>&1 | tee -a "$OUT"
curl -s "$PROM_URL/api/v1/alerts" > "$EVIDENCE_DIR/02-prometheus-alerts.json"
curl -s "http://127.0.0.1:${ALERTMANAGER_HOST_PORT:-9093}/api/v2/alerts" > "$EVIDENCE_DIR/02-alertmanager-alerts.json"
screenshot 07

wait "$K6_PID" || true
step "Fin du trafic d'erreurs, attente de la resolution (la fenetre de 5 min doit se vider)" | tee -a "$OUT"
wait_alert HighErrorRate inactive 900 | tee -a "$OUT"
sleep 40
{ step "Webhook apres resolution"; obs webhook; } 2>&1 | tee -a "$OUT"
echo "Resultat enregistre dans docs/evidence/02-error-500.txt"
