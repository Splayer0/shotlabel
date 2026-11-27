#!/usr/bin/env python3
"""Real-terminal test: run the curses UI inside a pty, send keystrokes, assert on results.

This catches the things a headless test cannot: curses init, drawing past the edge of
the window, terminfo, and whether the app actually exits cleanly.
"""
import fcntl
import os
import pty
import select
import struct
import subprocess
import sys
import tempfile
import termios
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
fails = []


def check(label, ok, detail=""):
    print(f"[{'ok  ' if ok else 'FAIL'}] {label}{'  ' + detail if detail else ''}")
    if not ok:
        fails.append(label)


def spawn(args, env, cols=100, rows=30):
    master, slave = pty.openpty()
    fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))
    p = subprocess.Popen(args, stdin=slave, stdout=slave, stderr=slave,
                         env=env, close_fds=True, start_new_session=True)
    os.close(slave)
    return p, master


def drain(master, seconds=0.6):
    out = b""
    end = time.time() + seconds
    while time.time() < end:
        r, _, _ = select.select([master], [], [], 0.1)
        if r:
            try:
                chunk = os.read(master, 65536)
            except OSError:
                break
            if not chunk:
                break
            out += chunk
    return out


def send(master, keys):
    os.write(master, keys.encode())
    time.sleep(0.25)


def main():
    tmp = tempfile.mkdtemp()
    # api backend against a local dummy: the UI never calls it during this test
    env = dict(os.environ)
    env.update({
        "TERM": "xterm-256color",
        "XDG_CONFIG_HOME": f"{tmp}/cfg",
        "XDG_STATE_HOME": f"{tmp}/state",
        "SHOTLABEL_NO_REEXEC": "1",
        "EXAMPLE_API_KEY": "sk-fake-000000",
        "HOME": os.environ.get("HOME", "/tmp"),
    })
    app = ["/usr/bin/python3", str(ROOT / "shotlabel")]

    # ---------- setup wizard, accepting the defaults ----------
    p, master = spawn(app + ["setup"], env)
    first = drain(master, 1.2)
    check("wizard painted", b"shotlabel setup" in first, first[:40].decode("utf-8", "replace").strip())
    check("wizard shows Q1", b"screenshots land" in first)
    send(master, "\r")            # accept dirs
    send(master, "\r")            # accept style
    send(master, "\r")            # accept backend
    drain(master, 1.0)
    send(master, "\r")
    time.sleep(1.0)
    p.wait(timeout=10)
    check("wizard exited cleanly", p.returncode == 0, f"rc={p.returncode}")
    conf = Path(f"{tmp}/cfg/shotlabel/config")
    check("wizard wrote config", conf.exists())
    if conf.exists():
        text = conf.read_text()
        check("config has watch dirs", "WATCH_DIRS=" in text)
        check("config has backend", "BACKEND=" in text)

    # ---------- settings editor ----------
    p, master = spawn(app + ["tui"], env)
    painted = drain(master, 1.4)
    check("editor painted", b"shotlabel" in painted)
    check("editor shows sections", b"Engine" in painted or b"Naming" in painted)
    check("editor shows keybinding bar", b"save" in painted)
    send(master, "l")             # Engine -> API
    send(master, "l")             # API -> Naming
    send(master, "\r")            # cycle style
    send(master, "s")             # save
    time.sleep(0.6)
    send(master, "q")
    time.sleep(0.8)
    try:
        p.wait(timeout=10)
        rc = p.returncode
    except subprocess.TimeoutExpired:
        p.kill()
        rc = "hung"
    check("editor exited", rc == 0, f"rc={rc}")
    text = conf.read_text() if conf.exists() else ""
    check("editor saved a style change", "STYLE=" in text, str([l for l in text.splitlines() if l.startswith("STYLE")]))

    # ---------- editor under a tiny window must not crash ----------
    p, master = spawn(app + ["tui"], env, cols=40, rows=10)
    drain(master, 1.3)
    send(master, "q")
    time.sleep(0.8)
    try:
        p.wait(timeout=8)
        rc = p.returncode
    except subprocess.TimeoutExpired:
        p.kill()
        rc = "hung"
    check("survives a 40x10 terminal", rc == 0, f"rc={rc}")

    print()
    if fails:
        print(f"FAILED: {len(fails)} -> {fails}")
        return 1
    print("all pty tests passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
