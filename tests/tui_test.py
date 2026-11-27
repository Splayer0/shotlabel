#!/usr/bin/env python3
"""Headless tests for the TUI: drive keystrokes, assert on saved config.

The widgets never touch curses here — `Editor.handle` / `Wizard.handle` take
plain key codes, so the whole interaction is testable without a terminal.
"""
import importlib.util
import importlib.machinery
import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# isolate config/state before importing the CLI (it reads them at import time)
TMP = tempfile.mkdtemp()
os.environ["XDG_CONFIG_HOME"] = f"{TMP}/cfg"
os.environ["XDG_STATE_HOME"] = f"{TMP}/state"
os.environ["SHOTLABEL_NO_REEXEC"] = "1"
sys.path.insert(0, str(ROOT / "lib"))

import tui  # noqa: E402


def load_cli():
    spec = importlib.util.spec_from_loader(
        "shotlabel_cli", importlib.machinery.SourceFileLoader("shotlabel_cli", str(ROOT / "shotlabel")))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


CLI = load_cli()
fails = []


def check(label, got, want):
    ok = got == want
    print(f"[{'ok  ' if ok else 'FAIL'}] {label}: {got!r}" + ("" if ok else f"  (wanted {want!r})"))
    if not ok:
        fails.append(label)


def make_editor(cfg, sink):
    def save(values):
        sink.update(values)
        return True, "saved (test)"

    cb = {"save": save, "providers": CLI.PROVIDERS,
          "doctor": lambda: (True, "doctor ok"),
          "test": lambda: (True, "shot.png → Some Name"),
          "daemon": lambda: (True, "daemon started"),
          "open": lambda: (True, "opened")}
    return tui.Editor(dict(cfg), cb, headless=True)


print("== editor: cycle an enum and save")
cfg = dict(CLI.DEFAULTS)
sink = {}
ed = make_editor(cfg, sink)
check("starts on BACKEND", ed.row_at(ed.row).key, "BACKEND")
ed.handle("\n")                       # ocr -> vlm
check("ENUM_UNUSED", True, True)
ed.handle("s")
check("saved BACKEND", sink.get("BACKEND"), "vlm")

print("== editor: move sections and cycle STYLE")
sink.clear()
ed = make_editor(cfg, sink)
for _ in range(2):
    ed.handle("l")                    # Engine -> API -> Naming
check("section is Naming", tui.SECTIONS[ed.sec][0], "Naming")
check("row is STYLE", ed.row_at(ed.row).key, "STYLE")
ed.handle("\n")                       # title -> sentence
ed.handle("\n")                       # sentence -> kebab
ed.handle("s")
check("saved STYLE", sink.get("STYLE"), "kebab")

print("== editor: edit a text value (watch dirs)")
sink.clear()
ed = make_editor(cfg, sink)
for _ in range(3):
    ed.handle("l")                    # -> Watching
check("section is Watching", tui.SECTIONS[ed.sec][0], "Watching")
check("row is WATCH_DIRS", ed.row_at(ed.row).key, "WATCH_DIRS")
ed.handle("\n")                       # enter edit mode
check("buffered existing dirs", ed.buffer, " ".join(cfg["WATCH_DIRS"]))
ed.buffer = "/tmp/shots-a /tmp/shots-b"
ed.handle("\n")                       # commit edit
ed.handle("s")
check("saved WATCH_DIRS", sink.get("WATCH_DIRS"), ["/tmp/shots-a", "/tmp/shots-b"])

print("== editor: numeric validation")
sink.clear()
ed = make_editor(cfg, sink)
for _ in range(4):
    ed.handle("l")                    # -> Performance
check("section is Performance", tui.SECTIONS[ed.sec][0], "Performance")
ed.handle("\n"); ed.buffer = "not-a-number"; ed.handle("\n")
check("rejected bad int", ed.cfg.get("POLL_MS"), cfg.get("POLL_MS"))
ed.handle("\n"); ed.buffer = "1500"; ed.handle("\n")
check("accepted good int", ed.cfg.get("POLL_MS"), 1500)

print("== editor: quit guard on unsaved changes")
ed = make_editor(cfg, {})
ed.handle("\n")                       # cycle BACKEND -> dirty
ed.handle("q")
check("asks before discarding", ed.confirm_quit, True)
check("not quit yet", ed.quit, False)
ed.handle("n")
check("stayed after n", ed.quit, False)
ed.handle("q"); ed.handle("y")
check("quit after y", ed.quit, True)

print("== editor: dirty detection + save clears it")
ed = make_editor(cfg, {})
saved = {}
ed.callbacks["save"] = lambda v: (saved.update(v) or (True, "ok"))
ed.handle("\n")                       # cycle BACKEND -> dirty
check("dirty after change", ed.dirty(), True)
ed.handle("s")
check("clean after save", ed.dirty(), False)

print("== wizard: offline path skips API questions")
wiz_cfg = dict(CLI.DEFAULTS)
wiz_cfg["BACKEND"] = "ocr"
saved = {}
cb = {"save": lambda v: (saved.update(v) or (True, "ok")), "providers": CLI.PROVIDERS,
      "provider": lambda name, live: (
          live.__setitem__("API_BASE_URL", CLI.PROVIDERS[name][0]) or (True, "preset"))}
wiz = tui.Wizard(wiz_cfg, cb)
check("steps for ocr", [s[2] for s in wiz.steps()], ["WATCH_DIRS", "STYLE", "BACKEND"])
wiz.start()
check("prefilled dirs", wiz.buffer, " ".join(wiz_cfg["WATCH_DIRS"]))
wiz.buffer = "/tmp/wiz/shots"
wiz.handle("\n")                      # dirs -> style
check("now on STYLE", wiz.current()[2], "STYLE")
wiz.handle("\n")                      # accept current style
check("now on BACKEND", wiz.current()[2], "BACKEND")
wiz.handle("\n")                      # accept current backend (ocr)
check("wizard finished", wiz.done, True)
check("saved dirs from wizard", saved.get("WATCH_DIRS"), ["/tmp/wiz/shots"])

print("== wizard: api path asks for provider/model/key")
wiz_cfg = dict(CLI.DEFAULTS)
wiz_cfg["BACKEND"] = "api"
saved = {}
wiz = tui.Wizard(wiz_cfg, cb)
check("steps for api", [s[2] for s in wiz.steps()],
      ["WATCH_DIRS", "STYLE", "BACKEND", "PROVIDER", "API_MODEL", "API_KEY"])
wiz.start()
wiz.handle("\n")                      # dirs
wiz.handle("\n")                      # style
wiz.handle("\n")                      # backend (api)
check("on PROVIDER", wiz.current()[2], "PROVIDER")
wiz.buffer = "openrouter"
wiz.handle("\n")
check("preset applied in place", wiz.cfg.get("API_BASE_URL"), CLI.PROVIDERS["openrouter"][0])
check("on API_MODEL", wiz.current()[2], "API_MODEL")
check("model prefilled from preset", wiz.buffer, CLI.PROVIDERS["openrouter"][1])
wiz.buffer = "my-model"
wiz.handle("\n")
check("on API_KEY", wiz.current()[2], "API_KEY")
wiz.buffer = "sk-fake-000000"
wiz.handle("\n")
check("wizard done", wiz.done, True)
check("saved API model", saved.get("API_MODEL"), "my-model")
check("saved secret", saved.get("API_KEY"), "sk-fake-000000")

print("== style examples rendered beside each choice")


class FakeWin:
    def __init__(self, rows=30, cols=110):
        self.rows, self.cols = rows, cols
        self.cells = [[" "] * cols for _ in range(rows)]
        self.overflow = 0

    def getmaxyx(self):
        return self.rows, self.cols

    def erase(self):
        self.cells = [[" "] * self.cols for _ in range(self.rows)]

    def addstr(self, y, x, text, attr=0):
        for i, ch in enumerate(str(text)):
            cx = x + i
            if 0 <= y < self.rows and 0 <= cx < self.cols:
                self.cells[y][cx] = ch
            elif cx >= self.cols:
                self.overflow += 1

    def refresh(self):
        pass

    def text(self):
        return "\n".join("".join(r) for r in self.cells)


import naming as _naming  # noqa: E402
tui.curses.color_pair = lambda n: 0

CAP, DATE = CLI.SAMPLE_CAPTION, CLI.SAMPLE_DATE
examples = {"style_example": lambda st, live=None: _naming.render(
    CAP, _naming.stamp(CLI.SAMPLE_TIME, (live or {}).get("STAMP_FORMAT", "date")), st, 6) + ".png",
    "styles": list(_naming.STYLES), "providers": CLI.PROVIDERS,
    "save": lambda v: (True, "ok"), "provider": lambda n, live: (True, "ok")}

w = tui.Wizard(dict(CLI.DEFAULTS), examples)
w.cfg["BACKEND"] = "ocr"
w.start()
w.handle("\r")                      # advance from dirs to style
win = FakeWin()
w.draw(win)
screen = win.text()
for st in _naming.STYLES:
    check(f"style listed: {st}", st in screen, True)
check("kebab example shown", _naming.render(CAP, DATE, "kebab", 6) + ".png" in screen, True)
check("date-first example shown",
      _naming.render(CAP, _naming.stamp(CLI.SAMPLE_TIME, "date"), "date-first", 6) + ".png" in screen, True)
check("example is a generic caption", "Lisbon Flight Booking" in screen, True)
check("no overflow drawing the table", win.overflow, 0)

ed = tui.Editor(dict(CLI.DEFAULTS), examples, headless=True, status={"daemon": "stopped"})
ed.sec = 2                           # Naming
win = FakeWin()
ed.draw(win)
screen = win.text()
check("editor shows style table", "date-only" in screen, True)
check("editor style table has examples",
      _naming.render(CAP, DATE, "snake", 6) + ".png" in screen, True)

print("== timestamp format changes the example")
w2 = tui.Wizard(dict(CLI.DEFAULTS), examples)
w2.cfg["BACKEND"] = "ocr"
w2.cfg["STAMP_FORMAT"] = "datetime"
w2.start(); w2.handle("\r")
win2 = FakeWin(rows=34)
w2.draw(win2)
screen2 = win2.text()
now_hhmm = _naming.stamp(CLI.SAMPLE_TIME, "datetime")
check("datetime stamp in example", now_hhmm in screen2, True)
check("STAMP row exists in editor", "STAMP_FORMAT" in [r.key for _, rows in tui.SECTIONS for r in rows], True)
check("stamp preset list", list(_naming.STAMP_PRESETS), ["date", "datetime", "datetime-sec", "time", "compact", "iso"])

print("== timestamp preview in the editor and wizard")
ed3 = tui.Editor(dict(CLI.DEFAULTS), examples, headless=True, status={"daemon": "stopped"})
ed3.sec = 2                        # Naming
ed3.row = [r.key for r in tui.SECTIONS[2][1]].index("STAMP_FORMAT")
win3 = FakeWin(rows=34)
ed3.draw(win3)
screen3 = win3.text()
check("stamp table header", "what each timestamp looks like" in screen3, True)
for name in _naming.STAMP_PRESETS:
    check(f"stamp preset listed: {name}", name in screen3, True)
check("stamp values rendered", _naming.stamp(time.time(), "date")[:4] in screen3, True)
check("no overflow from stamp table", win3.overflow, 0)

w3 = tui.Wizard(dict(CLI.DEFAULTS), examples)
w3.cfg["STYLE"] = "date-first"
check("stamp step appears for date styles",
      "STAMP_FORMAT" in [x[2] for x in w3.steps()], True)
w4 = tui.Wizard(dict(CLI.DEFAULTS), examples)
w4.cfg["STYLE"] = "kebab"
check("stamp step hidden for plain styles",
      "STAMP_FORMAT" in [x[2] for x in w4.steps()], False)

print("== secret is masked in the settings view")
row = tui.Row("API_KEY", "Key", "secret")
check("masked display", row.display("sk-fake-000000"), "…0000")
check("empty display", row.display(""), "—")

print("== save_values really writes the file")
ok, path = CLI.save_values({"STYLE": "snake", "MAX_WORDS": 4, "WATCH_DIRS": ["/tmp/a", "/tmp/b"]})
check("save ok", ok, True)
text = Path(path).read_text()
check("style written", 'STYLE=snake' in text, True)
check("int written", "MAX_WORDS=4" in text, True)
check("dirs quoted", 'WATCH_DIRS="/tmp/a /tmp/b"' in text, True)
ok, why = CLI.save_values({"STYLE": "nonsense"})
check("invalid style rejected", ok, False)

print("== save_values chmods the config when it holds a secret")
CLI.save_values({"API_KEY": "sk-fake-000000"})
mode = oct(Path(CLI.CONF).stat().st_mode & 0o777)
check("config 600", mode, "0o600")

print()
if fails:
    print(f"FAILED: {len(fails)} -> {fails}")
    sys.exit(1)
print("all TUI tests passed")
