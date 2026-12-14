"""Captures d'ecran du lab 14 avec Playwright (Chromium headless).

Usage : python scripts/capture-screenshots.py 01 02 05      (ou "all")
Les scenarios (scripts/0x-*.sh) appellent ce script AU MOMENT ou l'alerte est en firing.
Identifiants Grafana lus dans .env (GF_SECURITY_ADMIN_USER / GF_SECURITY_ADMIN_PASSWORD),
jamais affiches. Les images sont ecrites dans docs/screenshots/.

Installation : pip install playwright && python -m playwright install chromium
"""
import json
import os
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "screenshots"


def load_env():
    env = {}
    for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip()
    return env


ENV = load_env()
GRAFANA = f"http://127.0.0.1:{ENV.get('GRAFANA_HOST_PORT', '3000')}"
PROM = f"http://127.0.0.1:{ENV.get('PROMETHEUS_HOST_PORT', '9090')}"
AM = f"http://127.0.0.1:{ENV.get('ALERTMANAGER_HOST_PORT', '9093')}"
WEBHOOK = f"http://127.0.0.1:{ENV.get('WEBHOOK_HOST_PORT', '5001')}"
NODE = f"http://127.0.0.1:{ENV.get('NODE_HOST_PORT', '3001')}"


def explore_url(datasource, ds_type, expr_key, expr, minutes=15, extra=None):
    query = {"refId": "A", "datasource": {"type": ds_type, "uid": datasource}, expr_key: expr}
    query.update(extra or {})
    panes = {"a": {"datasource": datasource, "queries": [query], "range": {"from": f"now-{minutes}m", "to": "now"}}}
    return f"{GRAFANA}/explore?schemaVersion=1&orgId=1&panes=" + urllib.parse.quote(json.dumps(panes))


def recent_trace_id():
    """Genere une requete sur l'API Node et renvoie le trace_id lu dans Loki."""
    req = urllib.request.Request(f"{NODE}/api/products/1", headers={"Authorization": f"Bearer {ENV['API_KEY']}"})
    urllib.request.urlopen(req, timeout=10).read()
    time.sleep(8)
    loki = f"http://127.0.0.1:{ENV.get('LOKI_HOST_PORT', '3100')}"
    params = urllib.parse.urlencode({"query": '{compose_service="nodejs-backend"} | json | route="/api/products/:id" | trace_id!=""',
                                     "limit": 1, "direction": "backward",
                                     "start": time.time_ns() - 600 * 10**9, "end": time.time_ns()})
    data = json.loads(urllib.request.urlopen(f"{loki}/loki/api/v1/query_range?{params}", timeout=10).read())
    line = data["data"]["result"][0]["values"][0][1]
    return json.loads(line)["trace_id"]


class Shooter:
    def __init__(self, page):
        self.page = page
        self.logged = False

    def login(self):
        if self.logged:
            return
        p = self.page
        p.goto(f"{GRAFANA}/login")
        p.fill('input[name="user"]', ENV["GF_SECURITY_ADMIN_USER"])
        p.fill('input[name="password"]', ENV["GF_SECURITY_ADMIN_PASSWORD"])
        p.click('button[type="submit"]')
        p.wait_for_url(lambda u: "/login" not in u, timeout=20000)
        self.logged = True

    def shot(self, url, name, wait=6, grafana=False, full=False, scroll=None):
        if grafana:
            self.login()
        self.page.goto(url, wait_until="domcontentloaded")
        try:
            self.page.wait_for_load_state("networkidle", timeout=20000)
        except Exception:
            pass
        time.sleep(wait)
        if grafana:
            # VM chargee : on attend que Grafana ait fini ses requetes (bouton "Cancel" absent)
            for _ in range(60):
                if self.page.get_by_role("button", name="Cancel").count() == 0:
                    break
                time.sleep(1)
            time.sleep(2)
        if scroll:
            self.page.mouse.wheel(0, scroll)
            time.sleep(2)
        path = OUT / f"{name}.png"
        self.page.screenshot(path=str(path), full_page=full)
        print(f"  capture : docs/screenshots/{path.name}")


def dash(uid, minutes=30, extra=""):
    return f"{GRAFANA}/d/{uid}?orgId=1&from=now-{minutes}m&to=now&refresh=off{extra}"


def run(ids):
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1600, "height": 1000})
        s = Shooter(page)
        for i in ids:
            if i == "01":
                s.shot(f"{PROM}/targets", "01-prometheus-targets-up", full=True)
            elif i == "02":
                s.shot(dash("spring-backend-overview"), "02-grafana-spring-dashboard", wait=10, grafana=True)
            elif i == "03":
                s.shot(dash("nodejs-backend-overview", 15), "03-grafana-node-dashboard", wait=10, grafana=True)
            elif i == "04":
                s.shot(dash("laravel-backend-overview"), "04-grafana-laravel-dashboard", wait=10, grafana=True)
            elif i == "05":
                expr = '{compose_service=~"spring-backend|nodejs-backend|laravel-backend"} |~ "\\"(message|msg)\\":\\"request\\""'
                s.shot(explore_url("loki", "loki", "expr", expr, extra={"queryType": "range"}), "05-loki-explore-logs", wait=10, grafana=True)
            elif i == "06":
                trace_id = recent_trace_id()
                print(f"  trace_id utilise : {trace_id}")
                s.shot(explore_url("tempo", "tempo", "query", trace_id, extra={"queryType": "traceql"}), "06-tempo-trace", wait=10, grafana=True)
            elif i == "07":
                s.shot(f"{PROM}/alerts?state=firing", "07-alert-high-error-rate-firing-prometheus", full=True)
                s.shot(f"{AM}/#/alerts", "07-alert-high-error-rate-firing-alertmanager")
                s.shot(f"{GRAFANA}/alerting/list?search=HighErrorRate", "07-alert-high-error-rate-firing-grafana", wait=10, grafana=True)
                s.shot(f"{WEBHOOK}/", "07-alert-high-error-rate-firing-webhook")
                s.shot(dash("observabilite-overview", 15), "07-alert-high-error-rate-overview-dashboard", wait=10, grafana=True)
            elif i == "08":
                s.shot(f"{PROM}/alerts?state=firing", "08-alert-service-down-laravel-prometheus", full=True)
                s.shot(f"{PROM}/targets?search=laravel", "08-alert-service-down-laravel-targets")
                s.shot(f"{AM}/#/alerts", "08-alert-service-down-laravel-alertmanager")
            elif i == "09":
                s.shot(f"{GRAFANA}/alerting/list?search=ContainerMemory", "09-alert-memory-85-grafana", wait=10, grafana=True)
                s.shot(dash("nodejs-backend-overview", 15, "&viewPanel=panel-27"), "09-alert-memory-85-dashboard", wait=25, grafana=True)
                s.shot(f"{WEBHOOK}/", "09-alert-memory-85-webhook")
            elif i == "09-history":
                # meme panneau, fenetre fixe passee en argument (FROM_MS, TO_MS) : pour revoir un episode termine
                rng = f"{GRAFANA}/d/nodejs-backend-overview?orgId=1&from={os.environ['FROM_MS']}&to={os.environ['TO_MS']}&viewPanel=panel-27"
                s.shot(rng, "09-alert-memory-85-dashboard-historique", wait=25, grafana=True)
            elif i == "10":
                s.shot(f"{PROM}/alerts", "10-alert-resolved-prometheus", full=True)
                s.shot(f"{WEBHOOK}/", "10-alert-resolved-webhook")
            else:
                print(f"  identifiant inconnu : {i}")
        browser.close()


if __name__ == "__main__":
    args = sys.argv[1:] or ["all"]
    if args == ["all"]:
        args = ["01", "02", "03", "04", "05", "06", "10"]
    run(args)
