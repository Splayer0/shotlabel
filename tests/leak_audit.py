#!/usr/bin/env python3
"""Leak audit: catch paths, credentials and local-only terms in tracked files and history.

The repo itself must not name the things it is looking for, so anything specific lives in
~/.config/shotlabel/private-terms (one term per line, outside the repo) or in $PRIVATE_TERMS.
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TERMS_FILE = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "shotlabel/private-terms"

# Patterns that are leaks in any project, regardless of whose machine it is.
GENERIC = {
    "absolute home path": r"/home/(?!you\b|user\b|u\b|Pictures\b|temp\b)[a-z][\w.-]+/",
    "credential": r"sk-[A-Za-z0-9_\-]{12,}|ghp_[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16}|"
                  r"eyJ[A-Za-z0-9_\-]{20,}|xox[baprs]-[A-Za-z0-9-]{10,}",
    "email address": r"[\w.+-]+@[\w-]+\.[a-z]{2,}",
    "private ip": r"\b(10\.\d+|192\.168\.\d+|172\.(?:1[6-9]|2\d|3[01])\.\d+)\.\d+",
}


def private_terms() -> list[str]:
    terms = [t.strip() for t in os.environ.get("PRIVATE_TERMS", "").split(",") if t.strip()]
    if TERMS_FILE.exists():
        terms += [ln.strip() for ln in TERMS_FILE.read_text().splitlines()
                  if ln.strip() and not ln.strip().startswith("#")]
    return terms


def tracked_files() -> list[Path]:
    out = subprocess.run(["git", "-C", str(ROOT), "ls-files"], capture_output=True, text=True).stdout
    return [ROOT / f for f in out.splitlines() if f.strip()]


def scan_text(text: str, origin: str) -> int:
    hits = 0
    patterns = dict(GENERIC)
    for i, term in enumerate(private_terms(), 1):
        patterns[f"private term #{i}"] = re.escape(term)
    for name, pat in patterns.items():
        for m in re.finditer(pat, text, re.I):
            line = text[:m.start()].count("\n") + 1
            rows = text.splitlines()
            snippet = rows[line - 1].strip()[:110] if line - 1 < len(rows) else ""
            shown = m.group(0)
            shown = shown[:4] + "\u2026" if len(shown) > 6 else shown
            print(f"   {name:18s} {origin}:{line}  {snippet}")
            hits += 1
    return hits


def main() -> int:
    files = tracked_files()
    terms = private_terms()
    print(f"== scanned {len(files)} tracked files, {len(terms)} private term(s) loaded")
    hits = 0
    for f in files:
        try:
            hits += scan_text(f.read_text(errors="ignore"), str(f.relative_to(ROOT)))
        except OSError:
            continue

    print("\n== git authors")
    authors = subprocess.run(["git", "-C", str(ROOT), "log", "--format=%an <%ae>"],
                             capture_output=True, text=True).stdout.splitlines()
    for a in sorted(set(authors)):
        print(f"   {a}  ({authors.count(a)} commits)")
        if not re.search(r"@users\.noreply\.github\.com", a):
            print("   ^ address is not a GitHub noreply, it will be public")
            hits += 1

    print("\n== history blobs")
    log = subprocess.run(["git", "-C", str(ROOT), "log", "--all", "-p", "--format=commit %h"],
                         capture_output=True, text=True, errors="ignore").stdout
    hits += scan_text(log, "git log -p")

    print()
    if hits:
        print(f"FAILED: {hits} leak(s)")
        return 1
    print("clean: no paths, credentials, emails or private terms found")
    return 0


if __name__ == "__main__":
    sys.exit(main())
