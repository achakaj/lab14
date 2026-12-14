#!/usr/bin/env bash
# Fonctions communes aux scripts du lab 14 (a sourcer : . scripts/lib.sh)
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SCRIPTS_DIR="$ROOT_DIR/scripts"
EVIDENCE_DIR="$ROOT_DIR/docs/evidence"
mkdir -p "$EVIDENCE_DIR"

# variables du .env (ports, cle API, identifiants Grafana) sans les afficher
if [ -f "$ROOT_DIR/.env" ]; then
  set -a
  # shellcheck disable=SC1091
  . "$ROOT_DIR/.env"
  set +a
else
  echo "Fichier .env absent : cp .env.example .env puis remplir les valeurs" >&2
  exit 1
fi

PROM_URL="http://127.0.0.1:${PROMETHEUS_HOST_PORT:-9090}"
NETWORK="lab14-monitoring-net"
K6_IMAGE="grafana/k6:2.4.0"

# python3 sous Linux/macOS, python sous Windows (python3 y est parfois un faux raccourci du Store)
if python3 -c "" > /dev/null 2>&1; then PY=python3; else PY=python; fi
# MSYS2_ARG_CONV_EXCL : Git Bash ne doit pas reecrire "/api/..." dans les requetes
obs() { MSYS2_ARG_CONV_EXCL="*" "$PY" "$(docker_path "$SCRIPTS_DIR/obs.py")" "$@"; }

# chemin utilisable par "docker run -v" (Git Bash sous Windows a besoin du format C:/...)
docker_path() {
  if command -v cygpath > /dev/null 2>&1; then cygpath -m "$1"; else echo "$1"; fi
}

step() { printf '\n==== %s ====\n' "$*"; }
info() { printf '  -> %s\n' "$*"; }
now_utc() { date -u +%Y-%m-%dT%H:%M:%SZ; }

# k6 dans le reseau Docker du lab (atteint nodejs-backend:3000 etc. directement)
k6_run() {
  local script="$1"; shift
  MSYS_NO_PATHCONV=1 docker run --rm --network "$NETWORK" \
    -e API_KEY -v "$(docker_path "$SCRIPTS_DIR/k6"):/scripts:ro" "$@" \
    "$K6_IMAGE" run --quiet "/scripts/$script"
}

# attend qu'une alerte Prometheus atteigne l'etat voulu (firing ou inactive)
wait_alert() {
  local name="$1" wanted="$2" timeout="${3:-600}" waited=0 state
  while :; do
    state="$(obs alert-state "$name")"
    [ "$state" = "$wanted" ] && { info "$name : $state apres ${waited}s"; return 0; }
    if [ "$waited" -ge "$timeout" ]; then
      echo "  !! $name toujours '$state' apres ${timeout}s" >&2
      return 1
    fi
    sleep 10; waited=$((waited + 10))
    [ $((waited % 60)) -eq 0 ] && info "$name : $state (${waited}s)"
  done
}

# capture d'ecran Playwright (si disponible), sans bloquer le scenario si elle echoue
screenshot() {
  "$PY" "$SCRIPTS_DIR/capture-screenshots.py" "$@" || echo "  !! capture d'ecran impossible ($*)" >&2
}
