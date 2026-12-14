"""Exercice 3 (reflexion) : mesure reelle texte brut contre JSON structure.

Genere les MEMES 10 000 evenements de requete dans deux formats, puis mesure :
  - la taille brute et compressee (gzip) ;
  - le temps pour trouver tous les evenements status 500 :
      * grep sur le texte, grep sur le JSON (motif "status":500) ;
      * jq sur le JSON (vrai parsing) ; grep et jq lances dans le meme conteneur alpine ;
      * LogQL dans Loki : les deux fichiers sont pousses dans Loki (labels bench="text" et bench="json")
        puis interroges avec |= " status=500 " et | json | status="500".
Resultats ecrits dans docs/evidence/06-log-format-benchmark.txt (fichiers de logs dans docs/evidence/tmp/, non versionnes).
"""
import gzip
import json
import os
import random
import shutil
import statistics
import subprocess
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TMP = ROOT / "docs" / "evidence" / "tmp"
OUT = ROOT / "docs" / "evidence" / "06-log-format-benchmark.txt"
N = 10_000
LOKI = f"http://127.0.0.1:{os.environ.get('LOKI_HOST_PORT', '3100')}"

random.seed(14)
# label propre a chaque execution pour ne pas compter les lignes poussees par une execution precedente
RUN = datetime.now(timezone.utc).strftime("%H%M%S")
ROUTES = [("GET", "/api/products"), ("GET", "/api/products/:id"), ("POST", "/api/products"),
          ("PUT", "/api/products/:id"), ("DELETE", "/api/products/:id"), ("GET", "/api/stats/sales-by-category")]


def events():
    # horodatage proche de maintenant pour que Loki accepte les lignes
    t0 = datetime.now(timezone.utc) - timedelta(minutes=20)
    for i in range(N):
        method, route = random.choice(ROUTES)
        pid = random.randint(1, 500)
        path = route.replace(":id", str(pid))
        r = random.random()
        status = 500 if r < 0.03 else 404 if r < 0.08 else 201 if method == "POST" else 204 if method == "DELETE" else 200
        yield {
            "time": (t0 + timedelta(milliseconds=i * 100)).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
            "level": "error" if status >= 500 else "warn" if status >= 400 else "info",
            "service": "nodejs-backend", "msg": "request", "method": method, "route": route, "path": path,
            "status": status, "duration_ms": round(random.lognormvariate(3, 0.6), 2),
            "request_id": f"{random.getrandbits(64):016x}", "trace_id": f"{random.getrandbits(128):032x}",
        }


def text_line(e):
    # format "classique" d'un log texte (type access log enrichi)
    return (f"{e['time']} {e['level'].upper():5} [{e['service']}] {e['method']} {e['path']} status={e['status']} "
            f"duration={e['duration_ms']}ms request_id={e['request_id']} trace_id={e['trace_id']}")


def human(n):
    return f"{n / 1024:.1f} Ko"


def docker_times():
    """grep et jq dans le meme conteneur alpine : 5 mesures de 10 executions, mediane en ms par execution."""
    tmp = str(TMP).replace("\\", "/")
    script = r'''
apk add -q --no-cache jq coreutils > /dev/null 2>&1
# copie dans le conteneur : sinon on mesure la lenteur du montage Windows, pas grep ou jq
mkdir -p /w && cp /d/events.txt /d/events.json /w/
# date de coreutils (celle de busybox n'a pas %N) ; 10 executions par mesure, resultat en us par execution
t() { s=$(date +%s%N); for k in 1 2 3 4 5 6 7 8 9 10; do "$@" > /dev/null; done; e=$(date +%s%N); echo $(( (e - s) / 10000 )); }
for i in 1 2 3 4 5; do
  echo "grep_text $(t grep -c ' status=500 ' /w/events.txt)"
  echo "grep_json $(t grep -c '"status":500' /w/events.json)"
  echo "jq_json $(t jq -c 'select(.status == 500)' /w/events.json)"
done
echo "count_grep_text $(grep -c ' status=500 ' /w/events.txt)"
echo "count_grep_json $(grep -c '"status":500' /w/events.json)"
echo "count_jq $(jq -c 'select(.status == 500)' /w/events.json | wc -l)"
'''
    res = subprocess.run(["docker", "run", "--rm", "-v", f"{tmp}:/d:ro", "alpine:3.22", "sh", "-c", script],
                         capture_output=True, text=True, env={**os.environ, "MSYS_NO_PATHCONV": "1"}, check=True)
    times, counts = {}, {}
    for line in res.stdout.split("\n"):
        if not line.strip():
            continue
        k, v = line.split()
        if k.startswith("count_"):
            counts[k[6:]] = int(v)
        else:
            times.setdefault(k, []).append(int(v) / 1000)
    return {k: statistics.median(v) for k, v in times.items()}, counts


def loki_push(label, lines, evs):
    streams = {"streams": [{"stream": {"bench": label, "job": "log-format-benchmark", "run": RUN},
                            "values": [[str(int(datetime.fromisoformat(e["time"].replace("Z", "+00:00")).timestamp() * 1e9)), l]
                                       for e, l in zip(evs, lines)]}]}
    req = urllib.request.Request(f"{LOKI}/loki/api/v1/push", data=json.dumps(streams).encode(),
                                 headers={"Content-Type": "application/json"})
    urllib.request.urlopen(req, timeout=30).read()


def loki_count(expr):
    end = time.time_ns()
    start = end - 3600 * 10**9
    q = f"sum(count_over_time({expr} [1h]))"
    params = urllib.parse.urlencode({"query": q, "time": end})
    durations, value = [], None
    for _ in range(5):
        t = time.perf_counter()
        data = json.loads(urllib.request.urlopen(f"{LOKI}/loki/api/v1/query?{params}", timeout=30).read())
        durations.append((time.perf_counter() - t) * 1000)
        value = data["data"]["result"][0]["value"][1] if data["data"]["result"] else "0"
    return statistics.median(durations), value


def main():
    if TMP.exists():
        shutil.rmtree(TMP)
    TMP.mkdir(parents=True)
    evs = list(events())
    txt = [text_line(e) for e in evs]
    js = [json.dumps(e, separators=(",", ":")) for e in evs]
    (TMP / "events.txt").write_text("\n".join(txt) + "\n", encoding="utf-8", newline="\n")
    (TMP / "events.json").write_text("\n".join(js) + "\n", encoding="utf-8", newline="\n")
    sizes = {}
    for name in ("events.txt", "events.json"):
        raw = (TMP / name).read_bytes()
        sizes[name] = (len(raw), len(gzip.compress(raw, 6)))
    expected = sum(1 for e in evs if e["status"] == 500)

    times, counts = docker_times()

    lines = [f"Benchmark texte brut contre JSON ({datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC), {N} evenements identiques",
             f"evenements status 500 attendus : {expected}", "",
             "Taille (octets) :",
             f"  texte : brut {sizes['events.txt'][0]} ({human(sizes['events.txt'][0])}), gzip {sizes['events.txt'][1]} ({human(sizes['events.txt'][1])})",
             f"  JSON  : brut {sizes['events.json'][0]} ({human(sizes['events.json'][0])}), gzip {sizes['events.json'][1]} ({human(sizes['events.json'][1])})",
             f"  surcout JSON : brut +{(sizes['events.json'][0] / sizes['events.txt'][0] - 1) * 100:.1f} %, gzip +{(sizes['events.json'][1] / sizes['events.txt'][1] - 1) * 100:.1f} %",
             f"  taux de compression gzip : texte {sizes['events.txt'][0] / sizes['events.txt'][1]:.1f}x, JSON {sizes['events.json'][0] / sizes['events.json'][1]:.1f}x", "",
             "Recherche des status 500 (mediane de 5 mesures de 10 executions, temps par execution, conteneur alpine:3.22) :",
             f"  grep ' status=500 ' sur le texte : {times['grep_text']:.1f} ms, {counts['grep_text']} lignes",
             f"  grep '\"status\":500' sur le JSON : {times['grep_json']:.1f} ms, {counts['grep_json']} lignes",
             f"  jq 'select(.status == 500)'     : {times['jq_json']:.1f} ms, {counts['jq']} lignes"]

    try:
        loki_push("text", txt, evs)
        loki_push("json", js, evs)
        time.sleep(5)
        t1, c1 = loki_count('{job="log-format-benchmark",bench="text",run="' + RUN + '"} |= " status=500 "')
        t2, c2 = loki_count('{job="log-format-benchmark",bench="json",run="' + RUN + '"} | json | status="500"')
        t3, c3 = loki_count('{job="log-format-benchmark",bench="json",run="' + RUN + '"} |= "\\"status\\":500"')
        lines += ["", "LogQL dans Loki (mediane de 5 requetes HTTP, sum(count_over_time(...[1h]))) :",
                  f"  texte, filtre de ligne |= \" status=500 \"   : {t1:.1f} ms, {c1} lignes",
                  f"  JSON, parseur | json | status=\"500\"        : {t2:.1f} ms, {c2} lignes",
                  f"  JSON, filtre de ligne |= \"\\\"status\\\":500\" : {t3:.1f} ms, {c3} lignes"]
    except Exception as exc:  # Loki non demarre
        lines += ["", f"LogQL : Loki injoignable ({exc})"]

    text = "\n".join(lines) + "\n"
    OUT.write_text(text, encoding="utf-8", newline="\n")
    print(text)


if __name__ == "__main__":
    main()
