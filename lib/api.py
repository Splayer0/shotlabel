"""shotlabel API backend — any OpenAI-compatible endpoint (OpenAI, OpenRouter, Groq,
Ollama, llama-server, LM Studio, vLLM, a self-hosted gateway, ...).

Two modes:
  vision — uploads the (downscaled) screenshot and asks a multimodal model to name it.
  text   — OCRs locally, uploads only the text lines. Cheap, works with text-only
           models, and keeps the pixels on your machine.

Nothing here is required for the offline backends; it's opt-in via BACKEND=api.
"""
from __future__ import annotations

import base64
import json
import os
import subprocess
import tempfile
import urllib.error
import urllib.request

SYSTEM = (
    "You name screenshots so they can be found later by filename. "
    "Rules, always:\n"
    "- Reply with the name only: 3 to 6 words, Title Case.\n"
    "- No quotes, no trailing period, no punctuation except what belongs in a product name "
    "(llama.cpp, VS Code, 4K).\n"
    "- Name the specific subject: the app or page, plus what is being looked at. "
    "Prefer concrete nouns from the screen over generic words like 'screen', 'window', "
    "'interface', 'page', 'image'.\n"
    "- Never start with 'Screenshot', 'Image', 'The', or 'This'.\n"
    "- Never explain, never answer a question, never add a second line.\n"
    "- If the screen shows a document, chat or page, use its title. "
    "If it shows an app, use app plus subject. If it is mostly empty, say what little is there."
)

# two text-mode shots so a strong model can see the expected shape (cheap: text only)
FEWSHOT = [
    ("Screen text: Sign in | Sign up | Pricing | ggml-org / llama.cpp | Pull requests | "
     "Fork 26.2k | Star 89.1k | LLM inference in C/C++",
     "llama.cpp GitHub Repository"),
    ("Screen text: Checkout TypeError on staging | payments.py line 42 | "
     "stripe create_charge failed | retry scheduled",
     "Checkout TypeError On Staging"),
]

PROMPT_VISION = "Name this screenshot."
PROMPT_TEXT = "Name this screenshot from the text on it."


def plausible(text: str) -> bool:
    """Reject replies that are really the input echoed back, or a paragraph."""
    t = (text or "").strip()
    if not t or len(t.split()) > 12 or t.count("|") > 1:
        return False
    if "\n" in t or not any(c.isalpha() for c in t):
        return False
    return True


class ApiError(RuntimeError):
    pass


def _b64_downscaled(path: str, max_side: int) -> str:
    tmp = tempfile.mkdtemp(prefix="shotlabel.")
    out = os.path.join(tmp, "in.png")
    try:
        try:
            subprocess.run(["magick", path, "-resize", f"{max_side}x{max_side}>", "-strip", out],
                           check=True, capture_output=True)
        except Exception:
            out = path
        with open(out, "rb") as f:
            return base64.b64encode(f.read()).decode()
    finally:
        if out != path:
            import shutil
            shutil.rmtree(tmp, ignore_errors=True)


class ApiBackend:
    """OpenAI-compatible chat/completions captioner."""

    name = "api"

    def __init__(self, cfg):
        self.cfg = cfg
        self.base = (cfg.get("API_BASE_URL") or "").rstrip("/")
        self.model = cfg.get("API_MODEL") or ""
        self.mode = (cfg.get("API_MODE") or "vision").lower()
        self.timeout = int(cfg.get("API_TIMEOUT") or 60)
        self.max_side = int(cfg.get("API_MAX_SIDE") or 1024)
        self.key_env = cfg.get("API_KEY_ENV") or "SHOTLABEL_API_KEY"
        self._key = cfg.get("API_KEY") or ""
        self._ocr = None

        if not self.base:
            raise RuntimeError("api backend needs API_BASE_URL (e.g. https://api.openai.com/v1)")
        if not self.model:
            raise RuntimeError("api backend needs API_MODEL (e.g. gpt-4o-mini)")

    # ---------------------------------------------------------------- helpers
    def key(self) -> str:
        # env var wins over the config file so keys don't have to live on disk
        env = os.environ.get(self.key_env)
        if not env:
            # pre-rename variable name, kept so old setups keep working
            alt = {"SHOTLABEL_API_KEY": "SNAPNAME_API_KEY", "SNAPNAME_API_KEY": "SHOTLABEL_API_KEY"}
            if self.key_env in alt:
                env = os.environ.get(alt[self.key_env])
        return env or self._key

    def _ocr_lines(self, path_text: str) -> str:
        self._ensure_ocr()
        lines = self._ocr.lines(path_text)
        return " | ".join(l.text.strip() for l in lines[:12])

    def _ensure_ocr(self):
        if self._ocr is None:
            from caption import Captioner
            self._ocr = Captioner(max_side_len=self.cfg.get("OCR_MAX_SIDE", 1600),
                                  threads=self.cfg.get("THREADS", 4))
        return self._ocr

    def _post(self, payload: dict) -> str:
        url = f"{self.base}/chat/completions"
        req = urllib.request.Request(url, json.dumps(payload).encode(),
                                     {"Content-Type": "application/json"})
        # Some gateways sit behind a WAF that bans Python-urllib's UA (Cloudflare 1010).
        req.add_header("User-Agent", self.cfg.get("API_USER_AGENT") or "shotlabel/0.1 (linux)")
        req.add_header("Accept", "application/json")
        key = self.key()
        if key:
            req.add_header("Authorization", f"Bearer {key}")
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                body = r.read()
        except urllib.error.HTTPError as e:
            detail = e.read()[:300].decode("utf-8", "replace").strip()
            hint = {
                401: "check API_KEY / API_KEY_ENV",
                403: "key lacks access to this model",
                404: "check API_BASE_URL (needs the /v1 part) and API_MODEL",
                429: "rate limited / out of quota",
            }.get(e.code, "")
            raise ApiError(f"HTTP {e.code} from {url}: {detail}" + (f" ({hint})" if hint else ""))
        except urllib.error.URLError as e:
            raise ApiError(f"cannot reach {url}: {e.reason}")
        except TimeoutError:
            raise ApiError(f"timed out after {self.timeout}s: {url}")

        try:
            d = json.loads(body)
            return (d["choices"][0]["message"]["content"] or "").strip()
        except (KeyError, IndexError, json.JSONDecodeError):
            raise ApiError(f"unexpected response shape: {body[:300]!r}")

    # ---------------------------------------------------------------- caption
    def caption(self, path: str) -> str:
        messages = [{"role": "system", "content": SYSTEM}]

        self.last_text = ""
        if self.mode == "text":
            lines = self._ocr_lines(path)
            self.last_text = lines
            if not lines:
                return ""
            # text-only few-shot: shows the expected shape without paying for images
            for user_text, answer in FEWSHOT:
                messages.append({"role": "user", "content": user_text})
                messages.append({"role": "assistant", "content": answer})
            messages.append({"role": "user", "content": f"Screen text: {lines}"})
        else:
            b64 = _b64_downscaled(path, self.max_side)
            messages.append({"role": "user", "content": [
                {"type": "text", "text": PROMPT_VISION},
                {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}},
            ]})

        out = self._post({
            "model": self.model,
            "messages": messages,
            "temperature": 0,
            "max_tokens": 32,
        })
        out = out.strip().strip('"').strip()
        if not plausible(out):
            # weak model / echoed prompt / truncated answer: name it the offline way instead
            try:
                return self._ensure_ocr().caption(path)
            except Exception:
                return ""
        return out

    # small preflight used by `shotlabel doctor`
    def check(self) -> str:
        out = self._post({
            "model": self.model,
            "messages": [{"role": "user", "content": "Reply with the single word: ok"}],
            "temperature": 0,
            "max_tokens": 8,
        })
        return out.strip()[:40]
