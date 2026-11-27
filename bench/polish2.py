#!/usr/bin/env python3
"""Polish test: OCR lines -> tiny instruct LLM -> title, via llama-server.

Measures what snaptitle-style naming would cost here: Vision OCR + on-device LLM.
"""
import json
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "lib"))
import caption as C  # noqa: E402

MODEL = ROOT / "bench/models/Qwen2.5-1.5B-Instruct-Q4_K_M.gguf"
SERVER = ROOT / "engine/llama-server"
PORT = 8799

SYSTEM = (
    "You name screenshots. You get the text read off a screen, in no particular order. "
    "Reply with ONE name: 3 to 6 words, Title Case, no quotes, no punctuation, no explanation. "
    "Name the app or page if the text makes it obvious."
)
SHOTS = [
    ("Sign in | Sign up | Pricing | ggml-org / llama.cpp | Pull requests | Fork 26.2k | Star 89.1k | LLM inference in C/C++",
     "llama.cpp GitHub Repository"),
    ("Search Wikipedia | Donate Create account Log in | Linux kernel | 66 languages | Wiki Loves Food 2026",
     "Linux Kernel Wikipedia"),
    ("AI made self-hosting fun again | 513 points by jlelse | 255 comments | Hacker News | login",
     "Hacker News Front Page"),
]


def ocr_lines(img, cap):
    return " | ".join(l.text.strip() for l in cap.lines(str(img))[:10])


def ask(text, model="qwen2.5-1.5b"):
    body = json.dumps({
        "messages": [
            {"role": "system", "content": SYSTEM},
            *[{"role": "user", "content": s} for s, _ in SHOTS],
            *[{"role": "assistant", "content": a} for _, a in SHOTS],
            {"role": "user", "content": text},
        ],
        "temperature": 0,
        "max_tokens": 24,
        "cache_prompt": True,
    }).encode()
    req = urllib.request.Request(f"http://127.0.0.1:{PORT}/v1/chat/completions", body,
                                 {"Content-Type": "application/json"})
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=180) as r:
        d = json.load(r)
    return d["choices"][0]["message"]["content"].strip(), time.time() - t0


def main():
    imgs = sys.argv[1:] or sorted((ROOT / "testimg").glob("*.png"))
    print("loading OCR...", flush=True)
    cap = C.Captioner(max_side_len=1600, threads=4)

    print(f"starting server {MODEL.name}...", flush=True)
    srv = subprocess.Popen([str(SERVER), "-m", str(MODEL), "--host", "127.0.0.1", "--port", str(PORT),
                            "-t", "6", "-c", "2048", "--no-warmup", "-np", "1"],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(120):
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{PORT}/health", timeout=1)
                break
            except Exception:
                time.sleep(0.5)

        for p in imgs:
            t0 = time.time()
            lines = ocr_lines(Path(p), cap)
            t_ocr = time.time() - t0
            if not lines:
                print(f"{Path(p).stem:16s} (no text)")
                continue
            title, t_llm = ask(lines)
            print(f"{Path(p).stem:16s} ocr {t_ocr:4.1f}s + llm {t_llm:4.1f}s = {t_ocr + t_llm:4.1f}s  -> {title}")
    finally:
        srv.terminate()


if __name__ == "__main__":
    main()
