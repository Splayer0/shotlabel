"""shotlabel vision backend — llama.cpp mtmd (fully offline)."""
from __future__ import annotations

import os
import subprocess
import tempfile

PROMPT = (
    "Write a short descriptive title for this screenshot in 3 to 6 words, in title case, "
    "no punctuation. Name the app or page if you can tell. Reply with only the title."
)


class VLM:
    def __init__(self, cli: str, model: str, mmproj: str, max_side: int = 768,
                 threads: int = 4, max_tokens: int = 40, timeout: int = 180):
        self.cli, self.model, self.mmproj = cli, model, mmproj
        self.max_side, self.threads, self.max_tokens, self.timeout = max_side, threads, max_tokens, timeout

    def available(self) -> bool:
        return os.access(self.cli, os.X_OK) and os.path.exists(self.model) and os.path.exists(self.mmproj)

    def _scaled(self, path: str) -> str:
        tmp = tempfile.mkdtemp(prefix="shotlabel.")
        out = os.path.join(tmp, "in.png")
        try:
            subprocess.run(["magick", path, "-resize", f"{self.max_side}x{self.max_side}>", "-strip", out],
                           check=True, capture_output=True)
        except Exception:
            out = path
        return out

    def caption(self, path: str) -> str:
        img = self._scaled(path)
        try:
            r = subprocess.run(
                [self.cli, "-m", self.model, "--mmproj", self.mmproj, "--image", img,
                 "-p", PROMPT, "-n", str(self.max_tokens), "--temp", "0",
                 "-t", str(self.threads), "--no-warmup"],
                capture_output=True, text=True, timeout=self.timeout,
            )
        finally:
            if img != path:
                import shutil
                shutil.rmtree(os.path.dirname(img), ignore_errors=True)
        lines = [l.strip() for l in r.stdout.replace("\r", "").splitlines() if l.strip()]
        return lines[-1] if lines else ""
