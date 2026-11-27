#!/usr/bin/env bash
# start shotlabel daemon detached from this shell (same way niri starts it at login)
cd "$HOME" || exit 1
mkdir -p "$HOME/.local/state/shotlabel"
exec setsid "$HOME/.local/bin/shotlabel" daemon \
    > "$HOME/.local/state/shotlabel/daemon.out" 2>&1 < /dev/null
