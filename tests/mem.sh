#!/usr/bin/env bash
# measure idle + peak RSS of the daemon while it names one screenshot
set -u
ROOT=$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)
T=$(mktemp -d)
export XDG_CONFIG_HOME="$T/config" XDG_STATE_HOME="$T/state"
mkdir -p "$T/config/shotlabel" "$T/shots"
printf 'WATCH_DIRS="%s/shots"\n' "$T" > "$T/config/shotlabel/config"

"$ROOT/shotlabel" daemon >"$T/log" 2>&1 &
DPID=$!
sleep 6
PID=$(pgrep -f "shotlabel daemon" | head -1)
idle=$(awk '/VmRSS/{print int($2/1024)}' /proc/$PID/status)
echo "idle RSS: ${idle}MB"

cp "$ROOT/testimg/b.png" "$T/shots/Screenshot from 2026-11-27 12-10-00.png"
peak=0
for i in $(seq 1 60); do
    r=$(awk '/VmHWM/{print int($2/1024)}' /proc/$PID/status 2>/dev/null || echo 0)
    [ "${r:-0}" -gt "$peak" ] && peak=$r
    ls "$T/shots" | grep -qv '^Screenshot from' && break
    sleep 0.5
done
echo "peak RSS: ${peak}MB"
ls "$T/shots"
cat "$T/log"
kill $DPID 2>/dev/null
rm -rf "$T"
