#!/usr/bin/env python3
"""Render the TUI layouts to plain text (same draw() code, fake window).

Handy for eyeballing layout without a terminal, and as a regression check that
nothing is drawn outside the screen.
"""
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TMP = tempfile.mkdtemp()
os.environ.setdefault("XDG_CONFIG_HOME", f"{TMP}/cfg")
os.environ.setdefault("XDG_STATE_HOME", f"{TMP}/state")
sys.path.insert(0, str(ROOT / "lib"))
import tui  # noqa: E402
import naming  # noqa: E402

# color_pair() needs an initialised screen; layouts do not care about colours
tui.curses.color_pair = lambda n: 0


class FakeWin:
    def __init__(self, rows, cols):
        self.rows, self.cols = rows, cols
        self.cells = [[" "] * cols for _ in range(rows)]
        self.overflows = 0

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
                self.overflows += 1

    def refresh(self):
        pass

    def text(self):
        return "\n".join("".join(r).rstrip() for r in self.cells)


def show(title, app, rows=26, cols=104):
    win = FakeWin(rows, cols)
    app.draw(win)
    print(f"--- {title} ({cols}x{rows}) " + "-" * (cols - len(title) - 8))
    print(win.text())
    print(f"    overflows: {win.overflows}")
    print()


CFG = {
    "WATCH_DIRS": ["/home/u/Pictures/Screenshots"], "BACKEND": "api", "STYLE": "title",
    "MAX_WORDS": 6, "POLL_MS": 800, "THREADS": 4, "OCR_MAX_SIDE": 1600, "IMG_MAX_SIDE": 768,
    "PROTECT_EXISTING": 1, "UNNAMED_GLOB": "^(Screenshot|IMG_)", "DATE_PREFIX": 0,
    "MODEL_PATH": "", "MMPROJ_PATH": "", "LLAMA_BIN": "",
    "API_BASE_URL": "https://api.example.com/v1", "API_MODEL": "gemini-2.5-flash",
    "API_MODE": "vision", "API_KEY": "", "API_KEY_ENV": "EXAMPLE_API_KEY",
    "API_TIMEOUT": 60, "API_MAX_SIDE": 1024, "API_USER_AGENT": "", "PROVIDER": "",
    "EXTS": ["png", "jpg", "jpeg", "webp"], "SKIP_BELOW_BYTES": 2000, "SETTLE_MS": 400,
    "STAMP_FORMAT": "date",
}
CB = {"save": lambda v: (True, "ok"), "providers": {"openrouter": ("https://openrouter.ai/api/v1", "google/gemini-2.5-flash")},
      "doctor": lambda: (True, "doctor: all good"), "test": lambda: (True, "Screenshot from … → Zed Editor Chat"),
      "daemon": lambda: (True, "daemon started"), "open": lambda: (True, "ok"),
      "provider": lambda n, live: (True, "preset"),
      "preview": lambda live: f"preview [{live.get('BACKEND')}]: Screenshot from 2026-11-27 13-04-00.png  →  "
                              f"Lisbon Flight Booking Confirmation.png",
      "styles": ["title", "sentence", "kebab", "snake", "camel", "lower", "date-first", "date-last", "date-only"],
      "style_example": lambda st, live=None: naming.render(
          "Lisbon Flight Booking Confirmation",
          naming.stamp(1795764333, (live or {}).get("STAMP_FORMAT", "date")), st, 6) + ".png"}

ed = tui.Editor(CFG, CB, headless=True, status={"daemon": "running"})
show("editor: Engine section", ed)
ed.handle("l"); ed.handle("l")
show("editor: Naming section", ed)
ed.cfg["STYLE"] = "kebab"
ed.editing = True; ed.buffer = "cust"
show("editor: inline edit", ed)
ed.editing = False

ed.cfg["STAMP_FORMAT"] = "datetime"
ed.row = 2   # select the Date/time part row
show("editor: timestamp presets preview", ed)
ed.cfg["STAMP_FORMAT"] = "date"
ed.sec = 5; ed.row = 1
show("editor: Actions section", ed)
ed.sec = 0; ed.row = 0

w = tui.Wizard(CFG, CB)
w.start()
show("wizard: step 1/4", w)
w.handle("\r")
show("wizard: style choice with examples", w)
w.buffer = "date-first"; w.handle("\r")
show("wizard: timestamp step (only for date styles)", w)
w.buffer = "datetime"; w.handle("\r")
w.handle("\r")
show("wizard: backend choice", w)
w.handle("\n")
show("wizard: provider list", w)
w.handle("\r"); w.buffer = "gemini-2.5-flash"; w.handle("\r")
show("wizard: api key (masked)", w)

print("tiny terminal check:")
tiny = FakeWin(12, 46)
ed2 = tui.Editor(CFG, CB, headless=True, status={"daemon": "stopped"})
ed2.draw(tiny)
print(tiny.text())
print(f"    overflows: {tiny.overflows}")
