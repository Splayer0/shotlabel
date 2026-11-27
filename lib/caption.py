#!/usr/bin/env python3
"""shotlabel captioner — turn a screenshot into a short raw title.

Two stages, both local:
  1. OCR the pixels (RapidOCR / PP-OCR, ONNX CPU) and rank the text lines by how
     "title-like" they are: font size, position, shape of the string.
  2. Optionally let a tiny local LLM rewrite the winning lines into one clean
     title (off by default — heuristic alone is already good on UI screenshots).

Non-text screenshots (photos, blank panels) fall through with an empty result so
the caller can hand off to a vision model.
"""
from __future__ import annotations

import logging
import os
import re
import sys
from dataclasses import dataclass

os.environ.setdefault("RAPIDOCR_LOG_LEVEL", "ERROR")

from rapidocr import RapidOCR  # noqa: E402

log = logging.getLogger("shotlabel")

CODEY = re.compile(
    r"(\(\)|=>|\{\}|;$|^\s*[<>]|^[/~.$]\s|^-\w|"
    r"\w+_\w+|\w+\.\w+\(|^[a-z_]+\s*=|"
    r"^(for|if|while|def|class|return|import|from|elif|else|print|func|var|let|const|pub|fn|impl|export|await|async|try|catch|except|with|lambda|echo|cd|ls|git|sudo|npm|pip|uv)\b|"
    r"^(#include|\$ |>>> )|"
    r"^[\d.:/\-]+$)"
)
URLY = re.compile(r"(https?://|www\.|@[\w.]+\.\w+|\w+\.(com|org|io|dev|in)\b)")
BULLET = re.compile(r"^[\u2022·]|^[-–—]\s|^\d+[.)]\s")
# browser/site chrome that OCR happily reads but that never names a screenshot well
CHROME = re.compile(
    r"^(sign in|sign up|log ?in|log ?out|register|pricing|docs|menu|search|search wikipedia|"
    r"donate|create account|home|about|contact|help|settings|read|edit|view|share|"
    r"skip to content|toggle navigation|back|next|cancel|ok|close|subscribe|newsletter|"
    r"accept|decline|cookies?)\b",
    re.I,
)
# tab bars / nav strips: a line made only of these words is never the subject
NAV = re.compile(
    r"^[\W_]*(code|issues|pull requests?|actions|projects?|wiki|security|insights|settings|"
    r"discussions?|releases|packages|deployments|branches|tags|contributors|commits|"
    r"files|explore|marketplace|notifications|profile|dashboard)[\W_]*$",
    re.I,
)
# counters like "Fork 26.2k", "1,234 stars", "89 comments" — decoration, never a subject
STATS = re.compile(r"\b\d[\d,.]*\s*(k|m|users?|stars?|forks?|commits?|comments?|views?|followers?)\b", re.I)



@dataclass
class Line:
    text: str
    box: list
    score: float = 0.0

    @property
    def h(self) -> float:
        return max(p[1] for p in self.box) - min(p[1] for p in self.box)

    @property
    def w(self) -> float:
        return max(p[0] for p in self.box) - min(p[0] for p in self.box)

    @property
    def y(self) -> float:
        return min(p[1] for p in self.box)

    @property
    def x(self) -> float:
        return min(p[0] for p in self.box)


def _score(ln: Line, img_w: int, img_h: int, median_h: float) -> float:
    t = ln.text.strip()
    words = t.split()
    n = len(words)
    s = 0.0

    # relative font size — the single strongest signal on UI screenshots
    rel = ln.h / max(median_h, 1.0)
    s += min(rel, 4.0) * 2.6

    # titles live high on the screen, but the top strip is usually browser/app chrome
    yfrac = ln.y / max(img_h, 1)
    if yfrac < 0.06:
        s -= 2.2
    elif yfrac < 0.45:
        s += 1.6
    elif yfrac < 0.7:
        s += 0.3
    else:
        s -= 0.6

    if CHROME.match(t):
        s -= 4.0
    if NAV.match(_scrub(t)):
        s -= 3.0
    if STATS.search(t):
        s -= 3.2
    # "owner / repo" or "app — document" headings are strong structural signals
    if re.search(r"\s/\s", t) and n <= 6:
        s += 1.0
    # running prose from a chat/terminal: starts lowercase, ends like a sentence
    if t[:1].islower() and t.rstrip().endswith((".", ",")):
        s -= 2.2

    # word-count sweet spot for a file name
    if 2 <= n <= 7:
        s += 2.0
    elif n == 1:
        s += 1.2
    elif n <= 10:
        s += 0.4
    else:
        s -= 1.5 - min(n, 30) * 0.05

    # shape of the string
    if CODEY.search(t):
        s -= 3.0
    if URLY.search(t):
        s -= 1.2
    if BULLET.match(t):
        s -= 0.6
    if t.rstrip().endswith((":", "(", "[")):
        s -= 0.8
    # sidebar/tree entries hug the left edge; page headings sit inside the content column
    if ln.x < img_w * 0.06 and n <= 3:
        s -= 1.0
    if sum(c.isdigit() for c in t) > max(2, len(t) * 0.3):
        s -= 2.0
    if not re.search(r"[A-Za-z]{3}", t):
        s -= 2.5
    if t.endswith((".", ",", ";")) and n > 6:
        s -= 1.0
    if len(t) > 60:
        s -= 1.0
    if ln.w > img_w * 0.75 and ln.h < median_h * 1.3:
        s -= 0.8
    # single stray glyphs / icons that OCR "reads"
    if len(t) <= 2 and n == 1:
        s -= 1.2
    return s


def _scrub(t: str) -> str:
    """Trim list numbers, vote arrows and trailing '(domain)' noise from OCR lines."""
    t = re.sub(r"^\s*[\d]{1,3}[.)]\s*(▲|▲[\s]*)?", "", t)
    t = re.sub(r"^\s*[▲•·▸>\u25a0-\u25ff\u2460-\u24ff]+[\s]*", "", t)
    t = re.sub(r"^[^\w\s]{1,3}\s*", "", t)          # leading glyph/icon junk
    t = re.sub(r"^[\u3220-\u9fff\u3000-\u303f]{1,2}\s+(?=[A-Za-z])", "", t)  # CJK icon glyphs
    t = re.sub(r"\s*\(([\w\-]+\.)+[a-z]{2,6}\)\s*$", "", t, flags=re.I)
    t = re.sub(r"\s*(\.{3}|…)\s*$", "", t)
    return t.strip()


def _join(lines: list[Line], limit: int = 7) -> str:
    """Pick the best line; glue a same-height neighbour on only when it's clearly part of it."""
    if not lines:
        return ""
    best = lines[0]
    out = _scrub(best.text)
    for other in lines[1:limit]:
        same_band = abs(other.h - best.h) / max(best.h, 1) < 0.18
        adjacent = abs(other.y - best.y) < best.h * 1.3
        strong = other.score > best.score * 0.88
        if same_band and adjacent and strong:
            cand = f"{out} {_scrub(other.text)}"
            if len(cand.split()) <= 8:
                out = cand
            break
    return out


class Captioner:
    def __init__(self, max_side_len: int = 1600, threads: int = 4, use_cls: bool = False):
        self.last_lines: list[str] = []
        params = {
            "Global.log_level": "error",
            "Global.max_side_len": max_side_len,
            "Global.use_cls": use_cls,
            "EngineConfig.onnxruntime.intra_op_num_threads": threads,
            "EngineConfig.onnxruntime.inter_op_num_threads": 1,
        }
        self.engine = RapidOCR(params=params)

    def lines(self, path: str) -> list[Line]:
        from PIL import Image

        res = self.engine(str(path))
        if res.boxes is None or len(res.boxes) == 0:
            return []
        with Image.open(path) as im:
            w, h = im.size
        out = [Line(t, b) for t, b in zip(res.txts, res.boxes)]
        med = sorted(l.h for l in out)[len(out) // 2]
        for ln in out:
            ln.score = _score(ln, w, h, med)
        out.sort(key=lambda l: -l.score)
        return out

    def caption(self, path: str) -> str:
        lines = self.lines(path)
        self.last_lines = [l.text.strip() for l in lines]
        return _join(lines)


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print("usage: caption.py [--rank] IMAGE...", file=sys.stderr)
        return 2
    rank = "--rank" in argv
    paths = [a for a in argv[1:] if not a.startswith("--")]
    cap = Captioner()
    for p in paths:
        if rank:
            lines = cap.lines(p)
            print(f"=== {p} ({len(lines)} lines)")
            for ln in lines[:6]:
                print(f"  {ln.score:6.2f} h={ln.h:5.1f} y={ln.y:6.1f}  {ln.text[:80]}")
        else:
            print(f"{p}\t{cap.caption(p)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
