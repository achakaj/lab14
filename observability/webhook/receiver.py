"""Petit recepteur de webhooks pour le lab 14.

Recoit les notifications d'Alertmanager (POST /alertmanager) et de Grafana (POST /grafana),
ecrit chaque alerte sur stdout (une ligne JSON, donc visible aussi dans Loki) et garde les
200 dernieres en memoire. GET / affiche un tableau HTML, GET /alerts.json renvoie le JSON.
Bibliotheque standard uniquement, aucune dependance.
"""
import html
import json
import sys
from collections import deque
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

RECEIVED = deque(maxlen=200)


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):  # pas de log d'acces texte
        pass

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(length) if length else b"{}"
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError:
            self.send_response(400)
            self.end_headers()
            return
        source = self.path.strip("/") or "unknown"
        for alert in payload.get("alerts", []):
            labels = alert.get("labels", {})
            entry = {
                "received_at": now(),
                "source": source,
                "status": alert.get("status"),
                "alertname": labels.get("alertname"),
                "app": labels.get("app") or labels.get("job") or labels.get("name"),
                "severity": labels.get("severity"),
                "summary": alert.get("annotations", {}).get("summary"),
                "startsAt": alert.get("startsAt"),
                "endsAt": alert.get("endsAt"),
                "labels": labels,
            }
            RECEIVED.appendleft(entry)
            print(json.dumps({"msg": "alert_received", **entry}), flush=True)
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(b'{"status":"ok"}')

    def do_GET(self):
        if self.path.startswith("/alerts.json"):
            body = json.dumps(list(RECEIVED), indent=2).encode()
            ctype = "application/json"
        elif self.path == "/health":
            body, ctype = b'{"status":"UP"}', "application/json"
        else:
            rows = "".join(
                "<tr class='{0}'><td>{1}</td><td>{2}</td><td><b>{0}</b></td><td>{3}</td>"
                "<td>{4}</td><td>{5}</td><td>{6}</td></tr>".format(
                    html.escape(str(a["status"])), html.escape(a["received_at"]), html.escape(a["source"]),
                    html.escape(str(a["alertname"])), html.escape(str(a["app"])),
                    html.escape(str(a["severity"])), html.escape(str(a["summary"])))
                for a in RECEIVED)
            body = (
                "<!DOCTYPE html><html><head><meta charset='utf-8'><title>Recepteur webhook lab 14</title>"
                "<meta http-equiv='refresh' content='10'><style>body{font-family:sans-serif;margin:20px}"
                "table{border-collapse:collapse}td,th{border:1px solid #ccc;padding:4px 8px;font-size:13px}"
                ".firing{background:#fde2e2}.resolved{background:#e2f6e2}</style></head><body>"
                "<h2>Alertes recues par le webhook (" + str(len(RECEIVED)) + ")</h2>"
                "<table><tr><th>Recue a (UTC)</th><th>Source</th><th>Statut</th><th>Alerte</th>"
                "<th>App / job</th><th>Severite</th><th>Resume</th></tr>" + rows + "</table></body></html>"
            ).encode()
            ctype = "text/html; charset=utf-8"
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 5001
    print(json.dumps({"msg": f"webhook-receiver en ecoute sur {port}"}), flush=True)
    ThreadingHTTPServer(("0.0.0.0", port), Handler).serve_forever()
