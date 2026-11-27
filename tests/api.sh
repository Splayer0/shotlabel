#!/usr/bin/env bash
# Prove the api backend against a real OpenAI-compatible server (llama-server),
# then check the error paths: bad model, bad key, unreachable host.
set -u
ROOT=$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)
T=$(mktemp -d)
export XDG_CONFIG_HOME="$T/cfg" XDG_STATE_HOME="$T/state"
mkdir -p "$T/cfg/shotlabel" "$T/shots"
export PATH="$ROOT:$PATH"

VLM="$ROOT/bench/models/SmolVLM2-500M-Q8.gguf"
PROJ="$ROOT/bench/models/mmproj-SmolVLM2-500M-Q8.gguf"
[ -f "$VLM" ] || { echo "skipping: bench model not present"; exit 0; }

echo "== start llama-server (OpenAI-compatible) on :8791"
"$ROOT/engine/llama-server" -m "$VLM" --mmproj "$PROJ" --host 127.0.0.1 --port 8791 \
    -t 6 -c 2048 --no-warmup >"$T/srv.log" 2>&1 &
SPID=$!
trap 'kill $SPID 2>/dev/null' EXIT
for i in $(seq 1 60); do
    curl -sf http://127.0.0.1:8791/health >/dev/null && break
    sleep 1
done

CONF="$T/cfg/shotlabel/config"
cat > "$CONF" <<EOF
WATCH_DIRS="$T/shots"
BACKEND=api
API_BASE_URL=http://127.0.0.1:8791/v1
API_MODEL=smolvlm2
API_MODE=vision
API_TIMEOUT=120
EOF
chmod 600 "$CONF"

echo "== doctor (vision mode)"
shotlabel doctor

echo "== name a real screenshot through the API"
shotlabel test "$ROOT/testimg/f_wiki-kernel.png" 2>&1 | grep -vE '^\[INFO|WARNING'

echo "== text mode (OCR locally, upload text only)"
sed -i 's/^API_MODE=.*/API_MODE=text/' "$CONF"
shotlabel test "$ROOT/testimg/f_gh-llamacpp.png" 2>&1 | grep -vE '^\[INFO|WARNING'

echo "== error path: unknown model"
sed -i 's/^API_MODE=.*/API_MODE=vision/' "$CONF"
sed -i 's/^API_MODEL=.*/API_MODEL=does-not-exist/' "$CONF"
shotlabel test "$ROOT/testimg/f_wiki-kernel.png" 2>&1 | tail -3

echo "== error path: unreachable host"
sed -i 's|^API_BASE_URL=.*|API_BASE_URL=http://127.0.0.1:9/v1|' "$CONF"
shotlabel test "$ROOT/testimg/f_wiki-kernel.png" 2>&1 | tail -3

echo "== error path: missing config values"
grep -v '^API_MODEL' "$CONF" > "$CONF.n" && mv "$CONF.n" "$CONF"
shotlabel test "$ROOT/testimg/f_wiki-kernel.png" 2>&1 | tail -3

echo "== doctor with a broken setup"
shotlabel doctor

echo "SANDBOX=$T"
