#!/usr/bin/env bash
# Exercice 2 : alerte Grafana "memoire du conteneur > 85 % de sa limite pendant plus de 2 minutes".
# On fait grossir nodejs-backend (mem_limit 256m) avec l'endpoint de debug POST /api/debug/memory,
# puis on libere la memoire (ou on redemarre le conteneur) pour voir la resolution.
. "$(dirname "$0")/lib.sh"
OUT="$EVIDENCE_DIR/04-memory-85.txt"
NODE_URL="http://127.0.0.1:${NODE_HOST_PORT:-3001}"
RATIO='max(container_memory_working_set_bytes{name="nodejs-backend"}) / max(container_spec_memory_limit_bytes{name="nodejs-backend"})'
TARGET="${TARGET_RATIO:-0.92}"

ratio() { obs query "$RATIO" | sed 's/.*=> //'; }

{
  step "Exercice 2 : memoire de nodejs-backend ($(now_utc))"
  info "limite : $(obs query 'max(container_spec_memory_limit_bytes{name="nodejs-backend"})')"
  info "ratio avant : $(ratio)"
} | tee "$OUT"

# allocation par paliers de 10 Mo jusqu'a depasser la cible (sans depasser la limite : OOM sinon)
for _ in $(seq 1 30); do
  r="$(ratio)"
  if "$PY" -c "import sys; sys.exit(0 if float('$r') >= $TARGET else 1)"; then break; fi
  curl -s -X POST -H "Authorization: Bearer $API_KEY" "$NODE_URL/api/debug/memory?mb=10" > /dev/null
  sleep 16   # cAdvisor + scrape toutes les 15 s
done
info "ratio apres allocation : $(ratio)" | tee -a "$OUT"

step "Attente de l'alerte Grafana ContainerMemoryAbove85 (for: 2m)" | tee -a "$OUT"
for i in $(seq 1 30); do
  if obs grafana-alerts | grep -q "Alerting.*nodejs-backend\|firing.*nodejs-backend"; then break; fi
  sleep 10
done
sleep 20
{
  step "Etat des regles Grafana ($(now_utc))"
  obs grafana-alerts
  info "ratio : $(ratio)"
  step "Webhook (notification Grafana)"; obs webhook
} 2>&1 | tee -a "$OUT"
screenshot 09

step "Liberation de la memoire" | tee -a "$OUT"
curl -s -X DELETE -H "Authorization: Bearer $API_KEY" "$NODE_URL/api/debug/memory" | tee -a "$OUT"; echo
sleep 45
r="$(ratio)"
if "$PY" -c "import sys; sys.exit(0 if float('$r') >= 0.80 else 1)"; then
  info "la memoire n'est pas rendue au systeme ($r) : redemarrage du conteneur" | tee -a "$OUT"
  docker restart nodejs-backend | tee -a "$OUT"
fi
for i in $(seq 1 30); do
  if ! obs grafana-alerts | grep -qi "alerting\|firing"; then break; fi
  sleep 10
done
sleep 30
{
  step "Apres resolution ($(now_utc))"
  info "ratio : $(ratio)"
  obs grafana-alerts
  step "Webhook"; obs webhook
} 2>&1 | tee -a "$OUT"
echo "Resultat enregistre dans docs/evidence/04-memory-85.txt"
