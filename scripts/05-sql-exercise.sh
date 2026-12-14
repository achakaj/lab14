#!/usr/bin/env bash
# Exercice 1 : histogramme nodejs_sql_query_duration_seconds sur une requete SQL lourde.
# 1) seed de 200 000 lignes dans la table sales, 2) 2 appels/s pendant 2 min, 3) mesures.
. "$(dirname "$0")/lib.sh"
OUT="$EVIDENCE_DIR/05-sql-exercise.txt"
ROWS="${ROWS:-200000}"

{
  step "Exercice 1 : seed de la table sales ($ROWS lignes)"
  docker exec nodejs-backend node scripts/seed-sales.js "$ROWS"
  step "Un appel de l'endpoint"
  curl -s -w '\n  temps total curl : %{time_total} s\n' -H "Authorization: Bearer $API_KEY" \
    "http://127.0.0.1:${NODE_HOST_PORT:-3001}/api/stats/sales-by-category?days=365" | cut -c1-400
} 2>&1 | tee "$OUT"

k6_run heavy-sql.js -e DURATION="${DURATION:-2m}" > "$EVIDENCE_DIR/05-k6-summary.txt" 2>&1
sleep 15
{
  step "Mesures Prometheus ($(now_utc))"
  info "p95 par requete (s) :"
  obs query 'histogram_quantile(0.95, sum by (le, query) (rate(nodejs_sql_query_duration_seconds_bucket[5m])))'
  info "moyenne par requete (s) :"
  obs query 'sum by (query) (rate(nodejs_sql_query_duration_seconds_sum[5m])) / sum by (query) (rate(nodejs_sql_query_duration_seconds_count[5m]))'
  info "nombre d'executions :"
  obs query 'sum by (query) (nodejs_sql_query_duration_seconds_count)'
  step "Resume k6"; cat "$EVIDENCE_DIR/05-k6-summary.txt"
} 2>&1 | tee -a "$OUT"
echo "Resultat enregistre dans docs/evidence/05-sql-exercise.txt"
