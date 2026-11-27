"""shotlabel TUI — curses-based setup wizard and settings editor.

Two things live here:

  * Wizard   — first-run / `shotlabel setup`: four questions, then a live test.
  * Editor   — `shotlabel tui`: every setting, grouped, editable, plus actions
               (doctor, test a file, start/stop the daemon).

The widgets are deliberately plain curses: no dependencies, works on the system
python, and the whole thing also runs headless so tests can drive it by feeding
keystrokes and asserting on the saved config.
"""
from __future__ import annotations

import curses
import os
import shutil
import textwrap
import time

import naming

# ---------------------------------------------------------------- theme
PAIR_NORMAL = 1
PAIR_TITLE = 2
PAIR_SELECT = 3
PAIR_DIM = 4
PAIR_WARN = 5
PAIR_OK = 6


def _init_colors() -> None:
    if not curses.has_colors():
        return
    curses.start_color()
    try:
        curses.use_default_colors()
        bg = -1
    except curses.error:
        bg = curses.COLOR_BLACK
    curses.init_pair(PAIR_NORMAL, curses.COLOR_WHITE, bg)
    curses.init_pair(PAIR_TITLE, curses.COLOR_CYAN, bg)
    curses.init_pair(PAIR_SELECT, curses.COLOR_BLACK, curses.COLOR_CYAN)
    curses.init_pair(PAIR_DIM, curses.COLOR_BLUE, bg)
    curses.init_pair(PAIR_WARN, curses.COLOR_RED, bg)
    curses.init_pair(PAIR_OK, curses.COLOR_GREEN, bg)


def _addstr(win, y, x, text, attr=0):
    h, w = win.getmaxyx()
    if y < 0 or y >= h or x >= w:
        return
    text = text[: max(0, w - x - 1)]
    try:
        win.addstr(y, x, text, attr)
    except curses.error:
        pass


def _wrap(text: str, width: int) -> list[str]:
    return textwrap.wrap(text, max(20, width)) or [""]


# ---------------------------------------------------------------- widgets
class Row:
    """One editable setting."""

    def __init__(self, key, label, kind="text", choices=None, hint="", secret=False):
        self.key, self.label, self.kind = key, label, kind
        self.choices = choices or []
        self.hint = hint
        self.secret = secret or key == "API_KEY"

    def display(self, value) -> str:
        if self.kind == "action":
            return "↵ run"
        if self.kind == "bool":
            return "on" if value else "off"
        if self.kind == "secret":
            return "…" + str(value)[-4:] if value and len(str(value)) > 8 else ("set" if value else "—")
        if value in (None, "", []):
            return "—"
        if isinstance(value, (list, tuple)):
            return " ".join(str(v) for v in value)
        return str(value)

    def cycle(self, value, step=1):
        if self.kind == "bool":
            return not bool(value)
        if self.kind == "enum" and self.choices:
            try:
                i = self.choices.index(str(value))
            except ValueError:
                i = 0
            return self.choices[(i + step) % len(self.choices)]
        return value


SECTIONS = [
    ("Engine", [
        Row("BACKEND", "How to name", "enum", ["ocr", "vlm", "hybrid", "api"],
            "ocr reads the screen text offline; api sends it to a model"),
        Row("API_MODE", "What the API sees", "enum", ["vision", "text"],
            "vision uploads the image, text uploads only the OCR words"),
    ]),
    ("API", [
        Row("PROVIDER", "Provider preset", "text", None, "openai, openrouter, groq, ollama … or blank"),
        Row("API_BASE_URL", "Base URL", "text", None, "must include /v1"),
        Row("API_MODEL", "Model", "text", None, "e.g. gemini-2.5-flash"),
        Row("API_KEY_ENV", "Key env var", "text", None, "variable name the key is read from"),
        Row("API_KEY", "Key in config", "secret", None, "prefer `shotlabel key --save` instead"),
        Row("API_TIMEOUT", "Timeout (s)", "int"),
        Row("API_MAX_SIDE", "Upload max px", "int", None, "image is downscaled to this"),
    ]),
    ("Naming", [
        Row("STYLE", "Style", "enum",
            ["title", "sentence", "kebab", "snake", "camel", "lower", "date-first", "date-last", "date-only"]),
        Row("MAX_WORDS", "Max words", "int"),
        Row("STAMP_FORMAT", "Date/time part", "enum", list(naming.STAMP_PRESETS),
            "date, datetime, time, compact, iso — or a strftime pattern"),
        Row("DATE_PREFIX", "Timestamp in front", "bool"),
        Row("PROTECT_EXISTING", "Leave real names alone", "bool"),
    ]),
    ("Watching", [
        Row("WATCH_DIRS", "Watch dirs", "dirs", None, "space separated"),
        Row("UNNAMED_GLOB", "Counts as unnamed", "text", None, "regex on the file stem"),
        Row("EXTS", "Extensions", "dirs"),
        Row("SKIP_BELOW_BYTES", "Skip files under (bytes)", "int"),
    ]),
    ("Performance", [
        Row("POLL_MS", "Poll interval (ms)", "int"),
        Row("THREADS", "OCR threads", "int"),
        Row("OCR_MAX_SIDE", "OCR max px", "int"),
        Row("SETTLE_MS", "Write-settle wait (ms)", "int"),
    ]),
    ("Actions", [
        Row("__doctor", "Run a checkup", "action", ["doctor"], "backend, model, key, watch dirs"),
        Row("__test", "Try it on the newest screenshot", "action", ["test"], "names one file, changes nothing"),
        Row("__daemon", "Start / stop the daemon", "action", ["daemon"], "toggles the watcher right now"),
        Row("__open", "Edit the raw config file", "action", ["open"], "$EDITOR on ~/.config/shotlabel/config"),
    ]),
]


def _style_table(win, y, x, styles, current, example_fn, width, rows_available, cfg=None):
    """One line per style: `kebab   lisbon-flight-booking.png`, current one highlighted."""
    for i, st in enumerate(styles):
        if i >= rows_available:
            break
        try:
            ex = example_fn(st, cfg or {})
        except Exception:
            ex = ""
        line = f" {st:<11s} {ex}"
        attr = curses.color_pair(PAIR_SELECT) if st == current else curses.color_pair(PAIR_DIM)
        _addstr(win, y + i, x, line[:width], attr)


def _stamp_table(win, y, x, current, width, rows_available, when=None):
    """One line per timestamp preset: `datetime   2026-11-27 14-05`, current highlighted."""
    when = time.time() if when is None else when
    for i, name in enumerate(naming.STAMP_PRESETS):
        if i >= rows_available:
            break
        try:
            value = naming.stamp(when, name)
        except Exception:
            value = ""
        line = f" {name:<13s} {value}"
        attr = curses.color_pair(PAIR_SELECT) if name == current else curses.color_pair(PAIR_DIM)
        _addstr(win, y + i, x, line[:width], attr)


# ---------------------------------------------------------------- editor app
class Editor:
    """Settings browser. Draws to a curses window, or runs headless for tests."""

    def __init__(self, cfg, callbacks=None, headless=False, status=None):
        self.cfg = dict(cfg)
        self.saved = dict(cfg)
        self.callbacks = callbacks or {}
        self.headless = headless
        self.sec = 0
        self.row = 0
        self.scroll = 0
        self.editing = False
        self.buffer = ""
        self.msg = ""
        self.msg_attr = 0
        self.status = status or {}
        self.quit = False
        self.confirm_quit = False

    # -- helpers ---------------------------------------------------------
    def rows(self):
        return SECTIONS[self.sec][1]

    def row_at(self, i):
        return self.rows()[i]

    def dirty(self):
        return any(self.cfg.get(k) != self.saved.get(k) for k in self.saved)

    def set_msg(self, text, attr=0):
        self.msg, self.msg_attr = text, attr

    def commit(self):
        changes = {k: self.cfg[k] for k in self.cfg if self.cfg.get(k) != self.saved.get(k)}
        if not changes:
            self.set_msg("nothing to save")
            return
        saver = self.callbacks.get("save")
        if not saver:
            self.set_msg("no saver wired", PAIR_WARN)
            return
        ok, detail = saver(changes)
        if ok:
            self.saved = dict(self.cfg)
            self.set_msg(f"saved: {', '.join(sorted(changes))}", PAIR_OK)
        else:
            self.set_msg(f"not saved: {detail}", PAIR_WARN)

    def action(self, name):
        fn = self.callbacks.get(name)
        if not fn:
            self.set_msg(f"'{name}' unavailable", PAIR_WARN)
            return
        ok, detail = fn()
        self.set_msg(detail, PAIR_OK if ok else PAIR_WARN)

    # -- input -----------------------------------------------------------
    def handle(self, ch):
        """ch: int (curses key) or single-char string from the headless feeder."""
        key = ch if isinstance(ch, int) else ord(ch)
        if self.confirm_quit:
            if key in (ord("y"), ord("Y")):
                self.quit = True
            elif key in (ord("n"), ord("N"), 27):
                self.confirm_quit = False
                self.set_msg("")
            return

        if self.editing:
            self._handle_edit(key)
            return

        if key in (curses.KEY_UP, ord("k")):
            self.row = (self.row - 1) % len(self.rows())
        elif key in (curses.KEY_DOWN, ord("j")):
            self.row = (self.row + 1) % len(self.rows())
        elif key in (curses.KEY_LEFT, ord("h")):
            self.sec = (self.sec - 1) % len(SECTIONS)
            self.row = 0
        elif key in (curses.KEY_RIGHT, ord("l"), 9):  # tab
            self.sec = (self.sec + 1) % len(SECTIONS)
            self.row = 0
        elif key in (10, 13, curses.KEY_ENTER, ord(" ")):
            self._activate()
        elif key in (ord("s"),):
            self.commit()
        elif key == ord("d"):
            r = self.row_at(self.row)
            self.cfg[r.key] = self.saved.get(r.key)
            self.set_msg(f"{r.key} reverted")
        elif key == ord("r"):
            self.action("doctor")
        elif key == ord("t"):
            self.action("test")
        elif key == ord("x"):
            self.action("daemon")
        elif key == ord("o"):
            self.action("open")
        elif key in (ord("q"), 27):
            if self.dirty():
                self.confirm_quit = True
                self.set_msg("unsaved changes — press y to quit anyway, n to stay", PAIR_WARN)
            else:
                self.quit = True

    def _activate(self):
        r = self.row_at(self.row)
        if r.kind == "action":
            self.action(r.choices[0])
            return
        cur = self.cfg.get(r.key)
        if r.kind in ("bool", "enum"):
            self.cfg[r.key] = r.cycle(cur)
            if r.key == "PROVIDER" and self.callbacks.get("provider"):
                ok, detail = self.callbacks["provider"](self.cfg[r.key], self.cfg)
                self.set_msg(detail, PAIR_OK if ok else PAIR_WARN)
        else:
            self.editing = True
            if r.kind == "secret" and cur:
                self.buffer = ""          # type a new key, never edit the old one
            elif isinstance(cur, (list, tuple)):
                self.buffer = " ".join(str(v) for v in cur)
            else:
                self.buffer = "" if cur is None else str(cur)

    def _handle_edit(self, key):
        r = self.row_at(self.row)
        if key in (10, 13, curses.KEY_ENTER):
            raw = self.buffer.strip()
            self.editing = False
            if r.kind == "int":
                try:
                    self.cfg[r.key] = int(raw) if raw else 0
                except ValueError:
                    self.set_msg(f"{r.key} needs a number", PAIR_WARN)
                    return
            elif r.kind == "dirs":
                self.cfg[r.key] = [p for p in raw.replace(":", " ").split() if p]
            else:
                self.cfg[r.key] = raw
            self.set_msg(f"edited {r.key} (s to save)")
        elif key in (27,):                # esc
            self.editing = False
            self.set_msg("cancelled")
        elif key in (curses.KEY_BACKSPACE, 127, 8):
            self.buffer = self.buffer[:-1]
        elif 32 <= key < 127:
            self.buffer += chr(key)

    # -- drawing ---------------------------------------------------------
    def draw(self, win):
        win.erase()
        h, w = win.getmaxyx()
        daemon = self.status.get("daemon", "unknown")
        ep = self.cfg.get("API_BASE_URL") or "offline"
        _addstr(win, 0, 0, " shotlabel ", curses.color_pair(PAIR_TITLE) | curses.A_BOLD)
        badge = f"daemon: {daemon} "
        head = (f"backend={self.cfg.get('BACKEND')}  names={self.cfg.get('STYLE')}  endpoint={ep}")
        room = w - 11 - (len(badge) + 2 if w >= 56 else 0)
        _addstr(win, 0, 10, head[: max(0, room)], curses.color_pair(PAIR_DIM))
        if w >= 56:
            dot = curses.color_pair(PAIR_OK) if daemon == "running" else curses.color_pair(PAIR_DIM)
            _addstr(win, 0, max(0, w - len(badge) - 1), badge, dot)

        # section tabs
        x = 1
        for i, (name, _) in enumerate(SECTIONS):
            attr = curses.color_pair(PAIR_SELECT) if i == self.sec else curses.color_pair(PAIR_DIM)
            _addstr(win, 2, x, f" {name} ", attr)
            x += len(name) + 2

        top = 4
        avail = h - top - 3
        if self.row < self.scroll:
            self.scroll = self.row
        elif self.row >= self.scroll + avail:
            self.scroll = self.row - avail + 1

        for i, r in enumerate(self.rows()[self.scroll:self.scroll + avail]):
            y = top + i
            idx = self.scroll + i
            sel = idx == self.row
            attr = curses.color_pair(PAIR_SELECT) if sel else curses.color_pair(PAIR_NORMAL)
            val = r.display(self.cfg.get(r.key))
            if self.editing and sel:
                val = self.buffer + "▎"
            label = f" {r.label}"
            if len(label) > 30:
                label = label[:29] + "…"
            _addstr(win, y, 1, label.ljust(30), attr)
            vattr = attr if sel else (curses.color_pair(PAIR_OK) if self.cfg.get(r.key) not in (None, "", []) else curses.color_pair(PAIR_DIM))
            _addstr(win, y, 32, val[: max(0, w - 34)], vattr)

        # style examples fill the empty space when the style row is selected
        r = self.row_at(self.row)
        if r.key == "STYLE" and self.callbacks.get("style_example"):
            start = top + len(self.rows()) + 1
            room = h - 5 - start
            if room >= 3:
                _addstr(win, start - 1, 1, " what each style produces", curses.color_pair(PAIR_TITLE))
                _style_table(win, start, 1, r.choices, self.cfg.get("STYLE"),
                             self.callbacks["style_example"], w - 2, room, self.cfg)

        if r.key == "STAMP_FORMAT":
            start = top + len(self.rows()) + 1
            room = h - 5 - start
            if room >= 3:
                _addstr(win, start - 1, 1, " what each timestamp looks like right now",
                        curses.color_pair(PAIR_TITLE))
                _stamp_table(win, start, 1, self.cfg.get("STAMP_FORMAT"), w - 2, room)

        # hint for the selected row
        if r.kind == "action":
            _addstr(win, h - 3, 1, "· " + (r.hint or "press enter to run"), curses.color_pair(PAIR_TITLE))
        elif r.hint:
            _addstr(win, h - 3, 1, "· " + r.hint, curses.color_pair(PAIR_DIM))

        # live preview: what a name would look like with the current settings
        if self.callbacks.get("preview"):
            try:
                _addstr(win, h - 4, 1, self.callbacks["preview"](self.cfg)[: w - 2],
                        curses.color_pair(PAIR_DIM))
            except Exception:
                pass
        if self.msg:
            _addstr(win, h - 2, 1, self.msg, self.msg_attr)
        bar = ("↑↓ move   ←→ section   enter edit/cycle   s save   d revert   "
               "r doctor   t test   x daemon   q quit")
        _addstr(win, h - 1, 0, bar, curses.A_REVERSE)
        win.refresh()


# ---------------------------------------------------------------- wizard
class Wizard:
    """First-run setup: four questions, then save and offer a test."""

    STEPS = [
        ("Where do your screenshots land?", "dirs", "WATCH_DIRS",
         "Space separated. Usually ~/Pictures/Screenshots; niri/KDE/GNOME all use something like it."),
        ("How should the names look?", "style", "STYLE",
         "This is applied locally, so changing it never re-asks the model."),
        ("How should the timestamp look?", "stamp", "STAMP_FORMAT",
         "Only asked when the style puts a date or time in the name."),
        ("How should screenshots be read?", "backend", "BACKEND",
         "ocr = offline, ~4s, no upload. api = a model of your choice, ~2s, uploads the image."),
        ("Which provider?", "provider", "PROVIDER",
         "Only asked when the backend is api. Blank keeps whatever is configured."),
        ("Which model?", "text", "API_MODEL",
         "Anything the provider serves. Gemini flash, gpt-4o-mini, qwen2.5-vl …"),
        ("API key", "secret", "API_KEY",
         "Typed here, saved with chmod 600. `shotlabel key --save` moves it to the env file instead."),
    ]

    def __init__(self, cfg, callbacks=None, headless=False):
        self.cfg = dict(cfg)
        self.callbacks = callbacks or {}
        self.headless = headless
        self.i = 0
        self.buffer = ""
        self.done = False
        self.msg = ""
        self.msg_attr = 0
        self.finished_summary = []

    def steps(self):
        """Skip the API questions when the offline backend was chosen."""
        backend = self.cfg.get("BACKEND")
        style = str(self.cfg.get("STYLE") or "")
        out = []
        for s in self.STEPS:
            if s[2] in ("PROVIDER", "API_MODEL", "API_KEY") and backend != "api":
                continue
            if s[2] == "STAMP_FORMAT" and not style.startswith("date"):
                continue
            out.append(s)
        return out

    def current(self):
        st = self.steps()
        return st[self.i] if self.i < len(st) else None

    def _prefill(self, kind, key):
        if kind == "provider":
            return ""
        v = self.cfg.get(key)
        if isinstance(v, (list, tuple)):
            return " ".join(str(x) for x in v)
        return "" if v is None else str(v)

    def start(self):
        self.buffer = self._prefill(*self.current()[1:3]) if self.current() else ""

    def handle(self, ch):
        key = ch if isinstance(ch, int) else ord(ch)
        st = self.current()
        if st is None:
            return
        title, kind, ckey, _hint = st

        if kind in ("style", "backend", "stamp"):
            choices = (["title", "sentence", "kebab", "snake", "camel", "lower", "date-first", "date-last", "date-only"]
                       if kind == "style" else
                       list(naming.STAMP_PRESETS) if kind == "stamp" else
                       ["ocr", "api", "vlm", "hybrid"])
            if key in (curses.KEY_UP, ord("k")):
                self.buffer = self._cycle(choices, -1)
            elif key in (curses.KEY_DOWN, ord("j")):
                self.buffer = self._cycle(choices, +1)
            elif key in (10, 13, curses.KEY_ENTER, ord(" ")):
                self.cfg[ckey] = self.buffer or choices[0]
                self._advance()
        elif kind == "provider":
            choices = [""] + sorted((self.callbacks.get("providers") or {}).keys())
            if key in (curses.KEY_UP, ord("k")):
                self.buffer = self._cycle(choices, -1)
            elif key in (curses.KEY_DOWN, ord("j")):
                self.buffer = self._cycle(choices, +1)
            elif key in (10, 13, curses.KEY_ENTER):
                # expand the preset here, not in a callback: the wizard owns the config dict
                presets = self.callbacks.get("providers") or {}
                if self.buffer and self.buffer in presets:
                    base, model = presets[self.buffer]
                    self.cfg["API_BASE_URL"] = base
                    if model:
                        self.cfg["API_MODEL"] = model
                if self.buffer and self.callbacks.get("provider"):
                    ok, detail = self.callbacks["provider"](self.buffer, self.cfg)
                    if not ok:
                        self.msg, self.msg_attr = detail, PAIR_WARN
                        return
                self.cfg[ckey] = self.buffer
                self._advance()
        else:
            if key in (10, 13, curses.KEY_ENTER):
                raw = self.buffer.strip()
                if kind == "dirs":
                    self.cfg[ckey] = [p for p in raw.replace(":", " ").split() if p]
                else:
                    self.cfg[ckey] = raw
                self._advance()
            elif key in (curses.KEY_BACKSPACE, 127, 8):
                self.buffer = self.buffer[:-1]
            elif 32 <= key < 127:
                self.buffer += chr(key)

    def _cycle(self, choices, step):
        cur = self.buffer or choices[0]
        try:
            i = choices.index(cur)
        except ValueError:
            i = 0
        return choices[(i + step) % len(choices)]

    def _advance(self):
        self.i += 1
        self.msg = ""
        if self.current() is None:
            self.finish()
        else:
            self.buffer = self._prefill(*self.current()[1:3])

    def finish(self):
        saver = self.callbacks.get("save")
        if not saver:
            self.done = True
            return
        ok, detail = saver({k: self.cfg[k] for k in self.cfg})
        if ok:
            self.done = True
        else:
            self.msg, self.msg_attr = f"could not save: {detail}", PAIR_WARN

    def draw(self, win):
        win.erase()
        h, w = win.getmaxyx()
        _addstr(win, 0, 0, " shotlabel setup ", curses.color_pair(PAIR_TITLE) | curses.A_BOLD)
        steps = self.steps()
        st = self.current()
        if st is None:
            _addstr(win, 2, 1, "done — config saved.", curses.color_pair(PAIR_OK))
            return
        title, kind, _k, hint = st

        _addstr(win, 2, 1, f"step {self.i + 1}/{len(steps)}", curses.color_pair(PAIR_DIM))
        y = 4
        for line in _wrap(title, w - 4):
            _addstr(win, y, 1, line, curses.A_BOLD)
            y += 1
        y += 1
        for line in _wrap(hint, w - 4):
            _addstr(win, y, 1, line, curses.color_pair(PAIR_DIM))
            y += 1
        y += 1

        if kind in ("style", "backend", "provider", "stamp"):
            choices = (list(self.callbacks.get("styles") or
                            ["title", "sentence", "kebab", "snake", "camel", "lower",
                             "date-first", "date-last", "date-only"])
                       if kind == "style" else
                       list(naming.STAMP_PRESETS) if kind == "stamp" else
                       ["ocr", "api", "vlm", "hybrid"] if kind == "backend" else
                       [""] + sorted((self.callbacks.get("providers") or {}).keys()))
            cur = self.buffer or choices[0]
            if kind == "stamp":
                _stamp_table(win, y, 1, cur, w - 2, max(1, h - y - 2))
            elif kind == "style" and self.callbacks.get("style_example"):
                _style_table(win, y, 1, choices, cur, self.callbacks["style_example"],
                             w - 2, max(1, h - y - 2), self.cfg)
            else:
                i = choices.index(cur) if cur in choices else 0
                lo = max(0, i - 4)
                for n, c in enumerate(choices[lo:lo + 9]):
                    if not c:
                        continue
                    attr = curses.color_pair(PAIR_SELECT) if c == cur else curses.color_pair(PAIR_DIM)
                    _addstr(win, y + n, 3, f" {c} ", attr)
        else:
            shown = ("•" * min(len(self.buffer), 40)) if kind == "secret" else self.buffer
            _addstr(win, y, 1, "> ", curses.color_pair(PAIR_TITLE))
            _addstr(win, y, 3, shown[-max(10, w - 6):] + "▎")

        if self.msg:
            _addstr(win, h - 2, 1, self.msg, self.msg_attr)
        bar = "↑↓ choose   enter next   esc quit" if kind in ("style", "backend", "provider", "stamp") \
            else "type, enter to continue   esc quit"
        _addstr(win, h - 1, 0, bar, curses.A_REVERSE)
        win.refresh()


# ---------------------------------------------------------------- front-ends
def run_editor(cfg, callbacks, status=None):
    """Interactive settings editor."""
    def _inner(stdscr):
        _init_colors()
        curses.curs_set(0)
        stdscr.keypad(True)
        app = Editor(cfg, callbacks, status=status)
        while not app.quit:
            app.draw(stdscr)
            app.handle(stdscr.getch())
        return app
    return curses.wrapper(_inner)


def run_wizard(cfg, callbacks):
    def _inner(stdscr):
        _init_colors()
        curses.curs_set(0)
        stdscr.keypad(True)
        app = Wizard(cfg, callbacks)
        app.start()
        while not app.done:
            app.draw(stdscr)
            ch = stdscr.getch()
            if ch == 27:
                break
            app.handle(ch)
        return app
    return curses.wrapper(_inner)


def drive(app, keys):
    """Headless driver used by tests: feed keys, return the app."""
    for k in keys:
        if isinstance(k, str) and len(k) > 1:
            for ch in k:
                app.handle(ch)
        else:
            app.handle(k)
    return app
