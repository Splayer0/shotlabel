#!/usr/bin/env bash
# end-to-end: daemon sees a new screenshot, names it, history + undo work.
set -u
ROOT=$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)
T=$(mktemp -d)
export XDG_CONFIG_HOME="$T/config" XDG_STATE_HOME="$T/state"
mkdir -p "$T/config/shotlabel" "$T/shots"
cat > "$T/config/shotlabel/config" <<EOF
WATCH_DIRS="$T/shots"
STYLE=title
MAX_WORDS=6
EOF

if ! "$ROOT/.venv/bin/python" -c 'import rapidocr' 2>/dev/null; then
    echo "SKIP: offline OCR backend not installed (no .venv with rapidocr)."
    echo "      run ./install.sh to enable this test, or set BACKEND=api and test manually."
    exit 0
fi

echo "== start daemon"
"$ROOT/shotlabel" daemon > "$T/daemon.log" 2>&1 &
DPID=$!
sleep 6

echo "== drop a screenshot in"
cp "$ROOT/testimg/b.png" "$T/shots/Screenshot from 2026-11-27 12-00-00.png"
for i in $(seq 1 30); do
    ls "$T/shots" | grep -qv '^Screenshot from' && break
    sleep 1
done
ls -la "$T/shots"

echo "== history"
"$ROOT/shotlabel" history

echo "== second shot, same content (collision handling)"
cp "$ROOT/testimg/b.png" "$T/shots/Screenshot from 2026-11-27 12-01-11.png"
sleep 12
ls "$T/shots"

echo "== undo 1"
"$ROOT/shotlabel" undo 1
ls "$T/shots"

kill $DPID 2>/dev/null
echo "== daemon log"
cat "$T/daemon.log"
echo "WORKDIR=$T"
