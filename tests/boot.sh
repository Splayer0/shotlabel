#!/usr/bin/env bash
# boot the daemon against the real config for a few seconds, no renames expected
set -u
export PATH="$HOME/.local/bin:$PATH"
timeout 8 shotlabel daemon 2>&1 | head -10
echo "exit: $?"
