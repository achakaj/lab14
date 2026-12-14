"""Petit outil en ligne de commande pour interroger la stack du lab 14 (bibliotheque standard).

  python scripts/obs.py query 'PROMQL'            -> resultat instantane, une ligne par serie
  python scripts/obs.py alerts                    -> alertes Prometheus (etat, labels)
  python scripts/obs.py am-alerts                 -> alertes actives dans Alertmanager
  python scripts/obs.py webhook                   -> notifications recues par le webhook
  python scripts/obs.py loki 'LOGQL' [minutes]    -> lignes Loki des N dernieres minutes
  python scripts/obs.py grafana-alerts            -> regles Grafana (exercice 2) et leur etat
  python scripts/obs.py alert-state NOM           -> affiche l'etat d'une alerte Prometheus (inactive/pending/firing)

Les ports sont lus dans l'environnement (valeurs du .env), par defaut ceux du lab.
"""
import base64
import json
import os
import sys
import time
import urllib.parse
import urllib.request

HOST = "http://127.0.0.1"
PROM = f"{HOST}:{os.environ.get('PROMETHEUS_HOST_PORT', '9090')}"
AM = f"{HOST}:{os.environ.get('ALERTMANAGER_HOST_PORT', '9093')}"
LOKI = f"{HOST}:{os.environ.get('LOKI_HOST_PORT', '3100')}"
GRAFANA = f"{HOST}:{os.environ.get('GRAFANA_HOST_PORT', '3000')}"
WEBHOOK = f"{HOST}:{os.environ.get('WEBHOOK_HOST_PORT', '5001')}"


def get(url, auth=None):
    req = urllib.request.Request(url)
    if auth:
        req.add_header("Authorization", "Basic " + base64.b64encode(auth.encode()).decode())
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.loads(r.read().decode())


def grafana_auth():
    return f"{os.environ.get('GF_SECURITY_ADMIN_USER', '')}:{os.environ.get('GF_SECURITY_ADMIN_PASSWORD', '')}"


def query(expr):
    data = get(f"{PROM}/api/v1/query?" + urllib.parse.urlencode({"query": expr}))
    out = []
    for s in data["data"]["result"]:
        labels = ",".join(f'{k}="{v}"' for k, v in sorted(s["metric"].items()))
        out.append(f"{{{labels}}} => {s['value'][1]}")
    return "\n".join(out) if out else "(aucune serie)"


def prom_alerts():
    data = get(f"{PROM}/api/v1/alerts")["data"]["alerts"]
    lines = []
    for a in data:
        l = a["labels"]
        lines.append(f"{a['state']:8} {l.get('alertname'):15} app={l.get('app', '-'):8} job={l.get('job', '-'):12} "
                     f"activeAt={a.get('activeAt')} value={a.get('value')}")
    return "\n".join(lines) if lines else "(aucune alerte pending ou firing)"


def alert_state(name):
    states = [a["state"] for a in get(f"{PROM}/api/v1/alerts")["data"]["alerts"] if a["labels"].get("alertname") == name]
    if "firing" in states:
        return "firing"
    return "pending" if "pending" in states else "inactive"


def am_alerts():
    data = get(f"{AM}/api/v2/alerts")
    lines = [f"{a['status']['state']:10} {a['labels'].get('alertname'):15} app={a['labels'].get('app', '-'):8} "
             f"job={a['labels'].get('job', '-'):12} startsAt={a['startsAt']}" for a in data]
    return "\n".join(lines) if lines else "(aucune alerte dans Alertmanager)"


def webhook():
    data = get(f"{WEBHOOK}/alerts.json")
    lines = [f"{a['received_at']} {a['source']:12} {str(a['status']):9} {str(a['alertname']):24} {a['app']}" for a in data]
    return "\n".join(lines) if lines else "(aucune notification recue)"


def loki(expr, minutes=10, limit=20):
    end = time.time_ns()
    start = end - int(minutes) * 60 * 10**9
    params = urllib.parse.urlencode({"query": expr, "start": start, "end": end, "limit": limit, "direction": "backward"})
    data = get(f"{LOKI}/loki/api/v1/query_range?{params}")["data"]
    lines = []
    if data["resultType"] == "streams":
        for stream in data["result"]:
            labels = ",".join(f'{k}="{v}"' for k, v in sorted(stream["stream"].items()) if k in ("compose_service", "container_name", "level"))
            for ts, line in stream["values"]:
                lines.append(f"{{{labels}}} {line}")
    else:
        for s in data["result"]:
            labels = ",".join(f'{k}="{v}"' for k, v in sorted(s["metric"].items()))
            pts = s["values"][-1] if s.get("values") else s.get("value")
            lines.append(f"{{{labels}}} dernier point => {pts[1]}")
    return "\n".join(lines[:limit]) if lines else "(aucune ligne)"


def grafana_alerts():
    data = get(f"{GRAFANA}/api/prometheus/grafana/api/v1/rules", grafana_auth())
    lines = []
    for g in data["data"]["groups"]:
        for r in g["rules"]:
            lines.append(f"regle {r['name']} : etat={r.get('state')} sante={r.get('health')}")
            for a in r.get("alerts", []):
                lines.append(f"   {a['state']:10} name={a['labels'].get('name')} valeur={a.get('value')} activeAt={a.get('activeAt')}")
    return "\n".join(lines)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "help"
    if cmd == "query":
        print(query(sys.argv[2]))
    elif cmd == "alerts":
        print(prom_alerts())
    elif cmd == "alert-state":
        print(alert_state(sys.argv[2]))
    elif cmd == "am-alerts":
        print(am_alerts())
    elif cmd == "webhook":
        print(webhook())
    elif cmd == "loki":
        print(loki(sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else 10, int(sys.argv[4]) if len(sys.argv) > 4 else 20))
    elif cmd == "grafana-alerts":
        print(grafana_alerts())
    else:
        print(__doc__)
