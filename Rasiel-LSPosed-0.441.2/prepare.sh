#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
SRC="$ROOT/app/src/main/java/dev/rasiel/bootstrap/RasielEntry.java"
URL="https://raw.githubusercontent.com/belalsalah74/Rasiel-inspection/main/RasielLSPatch/app/src/main/java/dev/rasiel/bootstrap/RasielEntry.java"

mkdir -p "$(dirname "$SRC")"
curl -fL --retry 3 "$URL" -o "$SRC"

python3 - "$SRC" <<'PY'
import pathlib, re, sys
p = pathlib.Path(sys.argv[1])
s = p.read_text()
replacements = {
    "DEX_SHA256": "4d74dabd58b4452a821fb664a4f35d20dbb2604f024f95fa2b72400c7d71f502",
    "SO_SHA256": "a5ad56125336169cf8ba9f2e5f01cf270b71209753fb9ecc894a4a7a609dd224",
}
for name, value in replacements.items():
    pattern = rf'({name}\s*=\s*)"[0-9a-f]{{64}}"'
    s, count = re.subn(pattern, rf'\g<1>"{value}"', s, count=1)
    if count != 1:
        raise SystemExit(f"Could not patch exactly one {name} constant")
p.write_text(s)
print("Prepared RasielEntry.java with uploaded payload hash pins.")
PY

(cd "$ROOT" && sha256sum -c PAYLOAD_SHA256.txt)
