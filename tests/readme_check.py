#!/usr/bin/env python3
"""Docs check: every config key and command is documented, fences balance, no secrets."""
import importlib.machinery
import importlib.util
import os
import re
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp()
os.environ["XDG_STATE_HOME"] = tempfile.mkdtemp()
os.environ["SHOTLABEL_NO_REEXEC"] = "1"
spec = importlib.util.spec_from_loader("c", importlib.machinery.SourceFileLoader("c", str(ROOT / "shotlabel")))
assert spec is not None and spec.loader is not None
CLI = importlib.util.module_from_spec(spec)
spec.loader.exec_module(CLI)

readme = (ROOT / "README.md").read_text()
fails = []


def check(label, ok, detail=""):
    print(f"[{'ok  ' if ok else 'FAIL'}] {label}{('  — ' + detail) if detail and not ok else ''}")
    if not ok:
        fails.append(label)


# every config key appears in the options table
for key in CLI.DEFAULTS:
    check(f"documented: {key}", f"`{key}`" in readme)

# every command appears
cmds = ["daemon", "test", "once", "tidy", "undo", "history", "find", "index",
        "bench", "config", "doctor", "key", "set", "tui", "setup", "version"]
for c in cmds:
    check(f"command documented: {c}", f"`shotlabel {c}" in readme)

# every style and stamp preset shows up
for st in CLI.naming.STYLES:
    check(f"style documented: {st}", st in readme)
for sp in CLI.naming.STAMP_PRESETS:
    check(f"stamp documented: {sp}", sp in readme)
for pr in CLI.PROVIDERS:
    check(f"provider documented: {pr}", pr in readme)

# structure
check("balanced code fences", readme.count("```") % 2 == 0, f"{readme.count('```')} fences")
check("has install section", "## Install" in readme)
check("has options table", "| key | default | meaning |" in readme)
check("mentions MIT", "MIT" in readme)

# no personal or secret material
for bad in ("sk-", "ghp_", "AKIA", "@gmail.com"):
    check(f"no secret/personal string: {bad!r}", bad.lower() not in readme.lower())
# /home/you is a placeholder; anything else after /home/ would be someone's account name
real_home = [m for m in re.findall(r"/home/([A-Za-z0-9_.-]+)", readme) if m != "you"]
check("no real home directory in README", real_home == [])

# anchors referenced in the contents list resolve
heads = {re.sub(r"[^a-z0-9]+", "-", h.lower()).strip("-")
         for h in re.findall(r"^#+ (.+)$", readme, re.M)}
for anchor in re.findall(r"\]\(#([a-z0-9-]+)\)", readme):
    check(f"anchor resolves: #{anchor}", anchor in heads)

print()
if fails:
    print(f"FAILED: {len(fails)} -> {fails}")
    sys.exit(1)
print(f"README checks passed ({len(readme.splitlines())} lines)")
