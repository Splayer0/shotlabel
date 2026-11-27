"""shotlabel naming styles — raw caption + timestamp → file name stem."""
from __future__ import annotations

import datetime as _dt
import re
import unicodedata

# How the date/time part looks. Values are strftime patterns; the TUI offers these by name,
# and anything unrecognised is treated as a raw strftime pattern for power users.
STAMP_PRESETS = {
    "date": "%Y-%m-%d",                 # 2026-11-27
    "datetime": "%Y-%m-%d %H-%M",       # 2026-11-27 14-05
    "datetime-sec": "%Y-%m-%d %H-%M-%S",  # 2026-11-27 14-05-33
    "time": "%H-%M-%S",                 # 14-05-33
    "compact": "%Y%m%d-%H%M%S",         # 20261127-140533
    "iso": "%Y-%m-%dT%H-%M-%S",         # 2026-11-27T14-05-33
}


def stamp(mtime: float, fmt: str = "date") -> str:
    """Format a file's mtime with a named preset (or a raw strftime pattern)."""
    pattern = STAMP_PRESETS.get((fmt or "date").strip(), fmt)
    return _dt.datetime.fromtimestamp(mtime).strftime(pattern)

FILLER = re.compile(
    r"^(this is (a|an|the) |the (image|screenshot) (shows|is) |image of |screenshot of |"
    r"a screenshot of |screenshot showing |it (is|appears to be) )",
    re.I,
)
WEAK_HEAD = re.compile(r"^(a|an|the|my|our|this|that)\s+", re.I)
# models love to answer "The title of the screenshot is: X" no matter what you ask
LEADING_LABEL = re.compile(
    r"^\s*(the\s+)?(title|name|caption|filename|file name|screenshot name)\s*"
    r"(of\s+(the\s+|this\s+)?(screenshot|image|screen))?\s*(is|:|-)?\s*",
    re.I,
)


def from_model(raw: str) -> str:
    """Reduce a model's chatty answer to just the name it means."""
    lines = [l.strip() for l in (raw or "").replace("\r", "").splitlines() if l.strip()]
    s = lines[-1] if lines else ""
    s = LEADING_LABEL.sub("", s).strip()
    # unwrap "quoted" or ‘quoted’ answers, with or without a trailing period
    m = re.match(r"^[\"'“‘](.+?)[\"'”’]\.?$", s)
    if m:
        s = m.group(1).strip()
    s = re.sub(r"^(?:->|=>|:)\s*", "", s)
    s = s.strip().strip("\"'“”‘’").strip()
    s = re.sub(r"^[*_#]+|[*_#]+$", "", s).strip()   # markdown emphasis
    return s


def _strip_junk(s: str) -> str:
    s = unicodedata.normalize("NFC", s)
    s = re.sub(r"```.*?```", " ", s, flags=re.S)
    s = re.sub(r"<[^>]*>", "", s)
    s = s.replace("`", "")
    s = re.sub(r"^\s*[-*#>\d]+[.)]?\s+", "", s)
    s = re.sub(r"\s+", " ", s).strip()
    s = s.strip("\"'“”‘’.,;:!?` ")
    return s


def _limit_words(s: str, n: int) -> str:
    w = s.split()
    return " ".join(w[:n]) if len(w) > n else s


def clean(raw: str, max_words: int = 6) -> str:
    s = _strip_junk(raw)
    while FILLER.match(s):
        s = FILLER.sub("", s)
    s = WEAK_HEAD.sub("", s)
    s = _limit_words(s, max_words)
    return s.strip() or "Screenshot"


def _title_case(s: str) -> str:
    small = {"a", "an", "the", "and", "or", "of", "in", "on", "at", "to", "for", "with", "vs", "via"}
    acronyms = {"llm", "llms", "ui", "ux", "api", "cli", "ai", "ml", "cpu", "gpu", "ce", "os", "ide",
                "css", "html", "http", "url", "pdf", "ssh", "tty", "vim", "json", "yaml", "sql", "lsp"}
    out = []
    for i, w in enumerate(s.split()):
        lw = w.lower()
        mixed = any(c.isupper() for c in w[1:])     # GitHubDesktop, macOS, iPhone
        if mixed or ("-" in w and w.islower()) or ("." in w and w.islower()):   # ggml-org, llama.cpp
            out.append(w)
        elif i and lw in small:
            out.append(lw)
        elif lw in acronyms:
            out.append(w.upper())
        else:
            out.append(lw[:1].upper() + lw[1:])
    return " ".join(out)


def _sentence(s: str) -> str:
    out = []
    for i, w in enumerate(s.split()):
        mixed = any(c.isupper() for c in w[1:]) or ("-" in w and w.islower())
        out.append(w if mixed else w.lower())
    s = " ".join(out)
    return s[:1].upper() + s[1:]


def render(raw: str, date: str, style: str = "title", max_words: int = 6) -> str:
    s = clean(raw, max_words)
    if style == "title":
        s = _title_case(s)
    elif style == "sentence":
        s = _sentence(s)
    elif style == "kebab":
        s = re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")
    elif style == "snake":
        s = re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")
    elif style == "camel":
        s = "".join(w[:1].upper() + w[1:].lower() for w in re.split(r"\W+", s) if w)
    elif style == "lower":
        s = s.lower()
    elif style == "date-first":
        s = f"{date} {_title_case(s)}"
    elif style == "date-last":
        s = f"{_title_case(s)} {date}"
    elif style == "date-only":
        s = date
    else:
        s = _title_case(s)
    s = s.replace("/", "-").lstrip(".")
    s = re.sub(r"\s+", " ", s).strip().rstrip(".")
    return s or "Screenshot"


STYLES = ("title", "sentence", "kebab", "snake", "camel", "lower", "date-first", "date-last", "date-only")
