#!/usr/bin/env python3
"""Tests for the search index: written on rename, searchable, cleaned up on undo."""
import importlib.machinery
import importlib.util
import json
import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TMP = tempfile.mkdtemp()
os.environ["XDG_CONFIG_HOME"] = f"{TMP}/cfg"
os.environ["XDG_STATE_HOME"] = f"{TMP}/state"
os.environ["SHOTLABEL_NO_REEXEC"] = "1"
sys.path.insert(0, str(ROOT / "lib"))

spec = importlib.util.spec_from_loader(
    "shotlabel_cli", importlib.machinery.SourceFileLoader("shotlabel_cli", str(ROOT / "shotlabel")))
assert spec is not None and spec.loader is not None
CLI = importlib.util.module_from_spec(spec)
spec.loader.exec_module(CLI)

fails = []


def check(label, got, want):
    ok = got == want
    print(f"[{'ok  ' if ok else 'FAIL'}] {label}: {got!r}" + ("" if ok else f"  (wanted {want!r})"))
    if not ok:
        fails.append(label)


shots = Path(f"{TMP}/shots")
shots.mkdir(parents=True)

print("== index a rename")
p1 = shots / "Discord Chat.png"
p1.write_bytes(b"x" * 4096)
CLI.index_add(p1, shots / "Screenshot from 2026-11-27 13-00-00.png",
              "Discord Chat Server Chat Channel",
              "Ticket Triage Dashboard webhook turnstile endpoint")
p2 = shots / "Linux Kernel Wikipedia Article.png"
p2.write_bytes(b"y" * 4096)
CLI.index_add(p2, shots / "Screenshot from 2026-11-27 14-00-00.png",
              "Linux Kernel Wikipedia Article", "Linux kernel syscall POSIX")

rows = CLI.index_read()
check("two records", len(rows), 2)

print("== keyword search")
import io
from contextlib import redirect_stdout


def cap(args, limit=20, as_json=False):
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = CLI.cmd_find(args, limit, as_json)
    return rc, buf.getvalue()


rc, out = cap(["turnstile"])
check("finds by body text", "Discord Chat" in out, True)
check("does not leak the other file", "Linux Kernel" in out, False)
check("exit 0 on hit", rc, 0)

rc, out = cap(["linux", "posix"])
check("multi-term AND", "Linux Kernel" in out, True)
rc, out = cap(["posix", "turnstile"])   # one term in each file, never both
check("AND across files finds nothing", rc, 1)

rc, out = cap(["TICKET"])
check("case-insensitive", "Discord Chat" in out, True)

rc, out = cap(["2026-11-27 14-00-00"])
check("old screenshot name still searchable", "Linux Kernel" in out, True)

rc, out = cap(["turnstile"], as_json=True)
recs = json.loads(out)
check("json output", len(recs), 1)
check("json has path", recs[0]["path"].endswith("Discord Chat.png"), True)

rc, out = cap(["wiki", "linux"], limit=1)
check("limit respected", out.count("of 2 indexed"), 1)

print("== index_drop on undo")
dropped = CLI.index_drop([p1])
check("one dropped", dropped, 1)
check("only one left", len(CLI.index_read()), 1)
rc, out = cap(["turnstile"])
check("dropped record no longer found", rc, 1)

print("== indexing existing files")
(p3 := shots / "IMG_0042.png").write_bytes(b"z" * 4096)
CLI.index_add(p2, None, "", "")          # duplicate path: newest wins, still one row
buf = io.StringIO()
with redirect_stdout(buf):
    CLI.cmd_index([str(shots)])
out = buf.getvalue()
check("picks up the unindexed file", "IMG_0042" in str(CLI.index_read()), True)
# the dropped Discord file is on disk again, so indexing rightly re-adds it
check("dedupes by path, one row per file", len(CLI.index_read()), 3)

print("== index survives a broken line")
with CLI.INDEX.open("a") as f:
    f.write("this is not json\n")
check("bad line ignored", len(CLI.index_read()), 3)

print()
if fails:
    print(f"FAILED: {len(fails)} -> {fails}")
    sys.exit(1)
print("all index tests passed")
