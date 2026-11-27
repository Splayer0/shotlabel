#!/usr/bin/env bash
# clean-room: clone this repo into an empty HOME, install, and name a screenshot.
set -u
SRC=${1:-$HOME/Projects/shotlabel}
T=$(mktemp -d)
echo "sandbox: $T"
git clone -q "$SRC" "$T/src" || exit 1
mkdir -p "$T/home/Pictures/Screenshots"
cp "$SRC/testimg/b.png" "$T/home/Pictures/Screenshots/Screenshot from 2026-11-27 09-00-00.png"

cd "$T/src" || exit 1
echo "=== install (fresh clone, empty HOME) ==="
HOME="$T/home" XDG_CONFIG_HOME="$T/home/.config" XDG_STATE_HOME="$T/home/.local/state" \
    bash ./install.sh 2>&1 | tail -25

export HOME="$T/home"
export XDG_CONFIG_HOME="$T/home/.config" XDG_STATE_HOME="$T/home/.local/state"
export PATH="$HOME/.local/bin:$PATH"

echo "=== version / help ==="
shotlabel --version
echo "=== default config ==="
shotlabel config | head -4
echo "=== set folder + style ==="
shotlabel set WATCH_DIRS="$T/home/Pictures/Screenshots" STYLE=kebab
shotlabel config | grep -E '^(WATCH_DIRS|STYLE)'
echo "=== test a file ==="
shotlabel test "$T/home/Pictures/Screenshots/Screenshot from 2026-11-27 09-00-00.png" 2>&1 | grep -v INFO
echo "=== daemon 25s, drop a shot ==="
shotlabel daemon >"$T/daemon.log" 2>&1 &
DPID=$!
sleep 6
cp "$SRC/testimg/f_wiki-kernel.png" "$T/home/Pictures/Screenshots/Screenshot from 2026-11-27 09-05-00.png"
for i in $(seq 1 25); do
    ls "$T/home/Pictures/Screenshots" | grep -q 'wiki\|linux\|Linux' && break
    sleep 1
done
ls "$T/home/Pictures/Screenshots"
kill $DPID 2>/dev/null
echo "=== log ==="
cat "$T/daemon.log"
echo "SANDBOX=$T"
