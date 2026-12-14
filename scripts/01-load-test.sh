#!/usr/bin/env bash
# Scenario 1 : k6, 100 requetes/s pendant 3 minutes sur GET /api/products de l'API Node.js.
# A regarder pendant le test : dashboard "Node.js Backend Overview" (debit par route, p95, event loop).
. "$(dirname "$0")/lib.sh"
OUT="$EVIDENCE_DIR/01-load-test.txt"
DURATION="${DURATION:-3m}"

{
  step "Scenario 1 : charge constante 100 req/s pendant $DURATION sur nodejs-backend ($(now_utc))"
  info "Compteur avant : $(obs query 'sum(nodejs_http_requests_total{route="/api/products"})')"
  info "Ouvrir Grafana > Projet Backend - Observabilite > Node.js Backend Overview"
} | tee "$OUT"

# k6 en arriere-plan pour pouvoir mesurer et faire les captures pendant la charge
k6_run load-node.js -e DURATION="$DURATION" > "$EVIDENCE_DIR/01-k6-summary.txt" 2>&1 &
K6_PID=$!

sleep 150
{
  step "Pendant la charge (apres 150 s)"
  info "Debit Node par route (req/s, rate 1m) :"
  obs query 'sum by (route) (rate(nodejs_http_requests_total{job="nodejs-app"}[1m]))'
  info "Regle unifiee app:http_requests:rate1m :"
  obs query 'app:http_requests:rate1m'
  info "Latence p95 Node (s) :"
  obs query 'histogram_quantile(0.95, sum by (le) (rate(nodejs_http_request_duration_seconds_bucket{job="nodejs-app"}[1m])))'
  info "Event loop lag (s) :"
  obs query 'nodejs_eventloop_lag_seconds{job="nodejs-app"}'
  info "CPU du process Node (coeurs) :"
  obs query 'rate(process_cpu_seconds_total{job="nodejs-app"}[1m])'
} 2>&1 | tee -a "$OUT"
screenshot 03

wait "$K6_PID" || true
sleep 15
{
  step "Apres le test"
  info "Debit maximal observe (max_over_time de la regle 1m sur 5 min) :"
  obs query 'max_over_time(app:http_requests:rate1m{app="node"}[5m])'
  info "Compteur apres : $(obs query 'sum(nodejs_http_requests_total{route="/api/products"})')"
  step "Resume k6"
  cat "$EVIDENCE_DIR/01-k6-summary.txt"
} 2>&1 | tee -a "$OUT"
echo "Resultat enregistre dans docs/evidence/01-load-test.txt"
