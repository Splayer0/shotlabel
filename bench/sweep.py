#!/usr/bin/env python3
"""Sweep OCR max-side vs latency/quality on the test set."""
import sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "lib"))
import caption as C  # noqa: E402

imgs = sorted((ROOT / "testimg").glob("*.png"))
for side in (1600, 1280, 1000, 800):
    cap = C.Captioner(max_side_len=side, threads=4)
    total = 0.0
    line = []
    for p in imgs:
        t0 = time.time()
        txt = cap.caption(str(p))
        dt = time.time() - t0
        total += dt
        line.append(f"{p.stem[:6]}:{dt:.1f}s")
    print(f"side={side:5d}  total={total:5.1f}s  {' '.join(line)}")
    for p in imgs:
        print(f"          {p.stem:16s} -> {cap.caption(str(p))[:60]}")
