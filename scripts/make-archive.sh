#!/usr/bin/env bash
# Produit lab14.zip (rendu du lab) a la racine du projet, puis verifie qu'il ne contient aucun secret.
# Exclus : node_modules, vendor, target, .git, .env, volumes, logs, caches.
set -euo pipefail
ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT_DIR"
# python3 sous Linux/macOS, python sous Windows (python3 y est parfois un faux raccourci du Store)
if python3 -c "" > /dev/null 2>&1; then PY=python3; else PY=python; fi
rm -f lab14.zip

"$PY" - <<'PYEOF'
import os, zipfile, fnmatch
EXCLUDE_DIRS = {"node_modules", "vendor", "target", ".git", ".idea", ".vscode", "__pycache__", ".phpunit.cache", ".tmp"}
EXCLUDE_FILES = [".env", "*.log", "lab14.zip", "tmp-*.out", ".phpunit.result.cache", "*.local.json"]
count = 0
with zipfile.ZipFile("lab14.zip", "w", zipfile.ZIP_DEFLATED) as z:
    for root, dirs, files in os.walk("."):
        dirs[:] = sorted(d for d in dirs if d not in EXCLUDE_DIRS
                         and not root.replace("\\", "/").endswith("storage/framework")
                         # fichiers generes par le benchmark de l'exercice 3, regenerables
                         and not (d == "tmp" and root.replace("\\", "/").endswith("docs/evidence")))
        for f in sorted(files):
            if any(fnmatch.fnmatch(f, p) for p in EXCLUDE_FILES):
                continue
            path = os.path.join(root, f)
            z.write(path, os.path.join("lab14", os.path.relpath(path, ".")))
            count += 1
print(f"lab14.zip : {count} fichiers")
PYEOF

# verification : pas de .env et aucune valeur secrete du .env dans l'archive
"$PY" - <<'PYEOF'
import zipfile, re, os
z = zipfile.ZipFile("lab14.zip")
names = z.namelist()
bad = [n for n in names if n.endswith("/.env") or "/node_modules/" in n or "/vendor/" in n or "/target/" in n or "/.git/" in n]
secrets = []
if os.path.exists(".env"):
    for line in open(".env", encoding="utf-8"):
        m = re.match(r"\s*([A-Z0-9_]*(PASSWORD|KEY|TOKEN|SECRET)[A-Z0-9_]*)=(.+)", line)
        if m and len(m.group(3).strip()) >= 8:
            secrets.append((m.group(1), m.group(3).strip()))
leaks = []
for n in names:
    data = z.read(n)
    for k, v in secrets:
        if v.encode() in data:
            leaks.append((n, k))
size = os.path.getsize("lab14.zip")
print(f"taille : {size / 1024:.1f} Ko, {len(names)} entrees")
print("fichiers interdits :", bad or "aucun")
print("valeurs secretes du .env retrouvees :", [f"{k} dans {n}" for n, k in leaks] or "aucune")
if bad or leaks:
    raise SystemExit(1)
PYEOF
