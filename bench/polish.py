#!/usr/bin/env python3
"""Title polish: turn OCR lines into one clean title with a tiny local instruct model."""
import subprocess, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "lib"))
import caption as C  # noqa: E402

LLAMA = Path(__file__).resolve().parent.parent / "bench/cpu/llama-cli"
MODEL = Path(__file__).resolve().parent.parent / "bench/models/Qwen2.5-0.5B-Instruct-Q8_0.gguf"

FEWSHOT = """Screen text: Sign in | Sign up | Pricing | ggml-org / llama.cpp | Pull requests | Fork 26.2k | Star 89.1k
Name: llama.cpp GitHub Repository

Screen text: Search Wikipedia | Donate Create account Log in | Linux kernel | 66 languages | Wiki Loves Food
Name: Linux Kernel Wikipedia Article

Screen text: Checkout TypeError on staging | for y in range(H): | raw=bytearray()
Name: Checkout Error Review

Screen text: 1. AI made self-hosting fun again (janlukas.blog) | 513 points by jlelse | 255 comments
Name: Hacker News Front Page
"""


def polish(lines, timeout=60):
    screen = " | ".join(l.text.strip() for l in lines[:10])
    prompt = (
        "Name this screenshot from the text on it. Reply with 3-6 words in Title Case.\n"
        "No quotes, no punctuation, no explanation.\n\n"
        + FEWSHOT
        + f"\nScreen text: {screen}\nName:"
    )
    t0 = time.time()
    r = subprocess.run([str(LLAMA), "-m", str(MODEL), "-p", prompt, "-n", "20",
                        "--temp", "0", "-t", "8", "--no-warmup"],
                       capture_output=True, text=True, timeout=timeout)
    out = r.stdout.replace("\r", "")
    # llama-cli echoes the prompt; keep only what follows the last "Name:"
    tail = out.rsplit("Name:", 1)[-1]
    lines_out = [x.strip() for x in tail.splitlines() if x.strip()]
    return (lines_out[0] if lines_out else ""), time.time() - t0


if __name__ == "__main__":
    cap = C.Captioner()
    for p in sys.argv[1:]:
        ls = cap.lines(p)
        if not ls:
            print(f"{p}\t(no text)")
            continue
        title, dt = polish(ls)
        print(f"{Path(p).name:26s} {dt:5.2f}s  heuristic={C._join(ls)!r}")
        print(f"{'':26s}        llm={title!r}")
