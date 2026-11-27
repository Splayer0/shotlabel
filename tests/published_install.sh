#!/bin/bash
# The real thing: run the published curl one-liner against a throwaway HOME.
set -u
T=$(mktemp -d)
mkdir -p "$T/home"
echo "sandbox: $T"
HOME="$T/home" SHOTLABEL_HOME="$T/label" \
  bash -c 'curl -fsSL https://raw.githubusercontent.com/Splayer0/shotlabel/main/install.sh | bash' \
  > "$T/out.log" 2>&1
echo "installer exit: $?"
tail -14 "$T/out.log"
echo "--- cloned from github:"; git -C "$T/label" log --oneline -1 2>&1 | head -1
echo "--- binary + venv:"; ls -l "$T/home/.local/bin/shotlabel" 2>&1 | sed 's/.*->//'
"$T/label/.venv/bin/python" -c 'import rapidocr;print("ocr deps ok")' 2>&1 | tail -1
echo "--- it runs:"; HOME="$T/home" XDG_CONFIG_HOME="$T/home/.config" XDG_STATE_HOME="$T/home/.local/state" \
  "$T/home/.local/bin/shotlabel" --version
echo "SANDBOX=$T"
