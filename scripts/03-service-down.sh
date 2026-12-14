#!/usr/bin/env bash
# Scenario 3 : arret du conteneur laravel-backend, alerte ServiceDown, puis redemarrage et resolution.
# A regarder : Prometheus > Status > Targets (laravel-app DOWN) et > Alerts (ServiceDown).
. "$(dirname "$0")/lib.sh"
OUT="$EVIDENCE_DIR/03-service-down.txt"

{
  step "Scenario 3 : docker stop laravel-backend ($(now_utc))"
  info "up avant : $(obs query 'up{job="laravel-app"}')"
} | tee "$OUT"
docker stop laravel-backend | tee -a "$OUT"

wait_alert ServiceDown firing 180 | tee -a "$OUT"
sleep 30
{
  step "ServiceDown en firing ($(now_utc))"
  info "up apres l'arret : $(obs query 'up{job="laravel-app"}')"
  step "Alertes Prometheus"; obs alerts
  step "Alertes Alertmanager"; obs am-alerts
  step "Webhook"; obs webhook
} 2>&1 | tee -a "$OUT"
curl -s "$PROM_URL/api/v1/alerts" > "$EVIDENCE_DIR/03-prometheus-alerts.json"
curl -s "http://127.0.0.1:${ALERTMANAGER_HOST_PORT:-9093}/api/v2/alerts" > "$EVIDENCE_DIR/03-alertmanager-alerts.json"
screenshot 08

step "Redemarrage de laravel-backend" | tee -a "$OUT"
docker start laravel-backend | tee -a "$OUT"
for _ in $(seq 1 30); do
  [ "$(docker inspect -f '{{.State.Health.Status}}' laravel-backend)" = "healthy" ] && break
  sleep 5
done
info "etat du conteneur : $(docker inspect -f '{{.State.Health.Status}}' laravel-backend)" | tee -a "$OUT"
wait_alert ServiceDown inactive 180 | tee -a "$OUT"
sleep 40
{
  step "Apres resolution ($(now_utc))"
  info "up : $(obs query 'up{job="laravel-app"}')"
  step "Webhook (firing puis resolved)"; obs webhook
} 2>&1 | tee -a "$OUT"
screenshot 10
echo "Resultat enregistre dans docs/evidence/03-service-down.txt"
