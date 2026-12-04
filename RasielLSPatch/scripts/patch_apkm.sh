#!/usr/bin/env bash
set -euo pipefail

if [[ $# -ne 3 ]]; then
  echo "Usage: KEYSTORE_PASS='<private-password>' $0 <input.apkm> <lspatch.jar> <RasielBootstrap.apk>" >&2
  echo "Set INSTALL=1 to install the result over ADB after patching." >&2
  exit 2
fi

: "${KEYSTORE_PASS:?Set KEYSTORE_PASS to a private password (do not commit it)}"
APKM=$(realpath "$1")
LSPATCH=$(realpath "$2")
MODULE=$(realpath "$3")
ROOT=$(cd "$(dirname "$0")/.." && pwd)
OUT="$ROOT/out"
WORK="$OUT/work"
KEYSTORE="$OUT/rasiel-patch.jks"
PASS="$KEYSTORE_PASS"
ALIAS="rasiel"
INSTALL="${INSTALL:-0}"

for tool in unzip zipalign apksigner java keytool; do
  command -v "$tool" >/dev/null 2>&1 || { echo "Missing required tool: $tool" >&2; exit 1; }
done
if [[ "$INSTALL" == "1" ]]; then
  command -v adb >/dev/null 2>&1 || { echo "INSTALL=1 requires adb" >&2; exit 1; }
fi
[[ -f "$APKM" && -f "$LSPATCH" && -f "$MODULE" ]] || { echo "Input file not found" >&2; exit 1; }

umask 077
mkdir -p "$OUT"
rm -rf "$WORK" "$OUT/patched-base" "$OUT/signed-split"
mkdir -p "$WORK" "$OUT/patched-base" "$OUT/signed-split"
unzip -oq "$APKM" base.apk split_config.arm64_v8a.apk -d "$WORK"

if [[ ! -f "$KEYSTORE" ]]; then
  keytool -genkeypair -noprompt -storetype JKS \
    -keystore "$KEYSTORE" -storepass "$PASS" -keypass "$PASS" \
    -alias "$ALIAS" -keyalg RSA -keysize 2048 -validity 10000 \
    -dname "CN=Rasiel LSPatch" >/dev/null
fi

# Embed the module and use a dedicated signer so the split can be signed identically.
java -Dkeystore.type=JKS -jar "$LSPATCH" \
  -m "$MODULE" \
  -k "$KEYSTORE" "$PASS" "$ALIAS" "$PASS" \
  -l 2 \
  -o "$OUT/patched-base" \
  "$WORK/base.apk"

PATCHED_BASE=$(find "$OUT/patched-base" -maxdepth 1 -type f -name '*lspatched.apk' -print -quit)
[[ -n "$PATCHED_BASE" && -f "$PATCHED_BASE" ]] || { echo "LSPatch did not produce a patched base APK" >&2; exit 1; }

# Keep the original ARM64 split contents but replace its signer with the patcher's signer.
zipalign -P 16 -f -v 4 "$WORK/split_config.arm64_v8a.apk" "$OUT/signed-split/split_config.arm64_v8a.aligned.apk" >/dev/null
apksigner sign \
  --ks "$KEYSTORE" --ks-key-alias "$ALIAS" \
  --ks-pass "pass:$PASS" --key-pass "pass:$PASS" \
  --v1-signing-enabled false --v2-signing-enabled true --v3-signing-enabled true \
  --out "$OUT/signed-split/split_config.arm64_v8a.apk" \
  "$OUT/signed-split/split_config.arm64_v8a.aligned.apk"

apksigner verify --verbose "$PATCHED_BASE" >/dev/null
apksigner verify --verbose "$OUT/signed-split/split_config.arm64_v8a.apk" >/dev/null

cp "$MODULE" "$OUT/RasielBootstrap.apk"
cp "$PATCHED_BASE" "$OUT/base-lspatched.apk"

if [[ "$INSTALL" == "1" ]]; then
  adb install -r "$OUT/RasielBootstrap.apk"
  adb install-multiple -r \
    "$OUT/base-lspatched.apk" \
    "$OUT/signed-split/split_config.arm64_v8a.apk"
  echo "ADB install completed. Launch Pokémon GO and grant Display over other apps if prompted."
else
  echo "Patch files prepared; nothing was installed."
fi

echo "Patched base: $OUT/base-lspatched.apk"
echo "Signed ARM64 split: $OUT/signed-split/split_config.arm64_v8a.apk"
echo "Companion module: $OUT/RasielBootstrap.apk"
echo "Keep the same keystore and KEYSTORE_PASS for future updates."
