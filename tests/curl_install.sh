#!/bin/bash
# Verify the curl installer path: pipe install.sh into bash with no checkout around it.
set -u
SELF=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
SRC=$(cd "$SELF/.." && pwd)
T=$(mktemp -d)
echo "sandbox: $T"
mkdir -p "$T/home"
cd "$T" || exit 1
HOME="$T/home" \
SHOTLABEL_HOME="$T/label" \
SHOTLABEL_REPO="$SRC" \
  bash < "$SRC/install.sh" > "$T/install.log" 2>&1
rc=$?
echo "installer exit: $rc"
tail -12 "$T/install.log"
echo "--- cloned tree:"; ls "$T/label" 2>/dev/null | head -8
echo "--- symlink:"; ls -l "$T/home/.local/bin/" 2>/dev/null
echo "--- config written:"; ls "$T/home/.config/shotlabel/" 2>/dev/null
echo "--- runs from the clone:"
HOME="$T/home" "$T/home/.local/bin/shotlabel" --version 2>&1 | tail -2
HOME="$T/home" XDG_CONFIG_HOME="$T/home/.config" XDG_STATE_HOME="$T/home/.local/state" \
  "$T/home/.local/bin/shotlabel" config 2>&1 | head -3
echo "--- venv has the OCR engine:"
"$T/label/.venv/bin/python" -c 'import rapidocr; print("rapidocr ok")' 2>&1 | tail -1
echo "SANDBOX=$T"
