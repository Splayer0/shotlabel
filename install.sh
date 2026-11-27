#!/usr/bin/env bash
# shotlabel installer — works from a checkout or straight off the internet:
#
#   ./install.sh                          from a clone: deps + links
#   ./install.sh --with-vlm               also fetch llama.cpp + a vision model (~580MB)
#   curl -fsSL https://raw.githubusercontent.com/Splayer0/shotlabel/main/install.sh | bash
#
# Everything lands in the repo (or ~/.local/share/shotlabel when piped), plus a symlink in
# ~/.local/bin and a config in ~/.config/shotlabel. No root, no system packages.
set -euo pipefail

REPO_URL="${SHOTLABEL_REPO:-https://github.com/Splayer0/shotlabel.git}"
INSTALL_DIR="${SHOTLABEL_HOME:-$HOME/.local/share/shotlabel}"

WITH_VLM=0
for a in "$@"; do
    case "$a" in
        --with-vlm) WITH_VLM=1 ;;
        --help|-h) sed -n '2,10p' "${BASH_SOURCE[0]:-/dev/null}" 2>/dev/null | sed 's/^# \{0,1\}//'; exit 0 ;;
    esac
done

# --- where is "here"? a checkout, or a pipe with no file behind it -----------
self_path="${BASH_SOURCE[0]:-}"
ROOT=""
if [ -n "$self_path" ] && [ -f "$self_path" ]; then
    ROOT=$(cd "$(dirname "$self_path")" && pwd)
fi

if [ -z "$ROOT" ] || [ ! -f "$ROOT/shotlabel" ]; then
    echo "==> fetching shotlabel into $INSTALL_DIR"
    command -v git >/dev/null || { echo "git is required for the curl installer"; exit 1; }
    if [ -d "$INSTALL_DIR/.git" ]; then
        git -C "$INSTALL_DIR" fetch --depth 1 origin >/dev/null 2>&1 || true
        git -C "$INSTALL_DIR" pull --ff-only --quiet || true
    else
        mkdir -p "$(dirname "$INSTALL_DIR")"
        git clone --depth 1 --quiet "$REPO_URL" "$INSTALL_DIR"
    fi
    ROOT=$INSTALL_DIR
fi
cd "$ROOT"
[ -f shotlabel ] || { echo "install.sh: $ROOT does not look like a shotlabel checkout (no ./shotlabel). Set SHOTLABEL_REPO to the right repo."; exit 1; }
echo "==> installing from $ROOT"

# --- OCR deps ---------------------------------------------------------------
echo "==> python venv (OCR engine — offline backend, API text mode, and fallbacks)"
command -v uv >/dev/null || { echo "uv not found — install it first: https://docs.astral.sh/uv/"; exit 1; }
uv venv --python 3.12 .venv >/dev/null 2>&1 || true
uv pip install --python .venv/bin/python -q rapidocr onnxruntime pillow

# --- optional local vision model -------------------------------------------
if [ "$WITH_VLM" = 1 ]; then
    echo "==> llama.cpp engine (vision backend)"
    if [ ! -x engine/llama-mtmd-cli ]; then
        TAG=${LLAMA_TAG:-b12807}
        tmp=$(mktemp -d)
        curl -fL --progress-bar -o "$tmp/llama.tar.gz" \
            "https://github.com/ggml-org/llama.cpp/releases/download/${TAG}/llama-${TAG}-bin-ubuntu-x64.tar.gz"
        mkdir -p engine && tar xzf "$tmp/llama.tar.gz" -C engine --strip-components=1
        rm -rf "$tmp"
    fi
    engine/llama-mtmd-cli --version | head -1

    if [ ! -f models/model.gguf ]; then
        echo "==> vision model (SmolVLM2-500M Q8, ~520MB)"
        mkdir -p models
        B=https://huggingface.co/ggml-org/SmolVLM2-500M-Video-Instruct-GGUF/resolve/main
        curl -fL -o models/model.gguf  "$B/SmolVLM2-500M-Video-Instruct-Q8_0.gguf"
        curl -fL -o models/mmproj.gguf "$B/mmproj-SmolVLM2-500M-Video-Instruct-Q8_0.gguf"
    fi
fi

# --- links + config --------------------------------------------------------
echo "==> links + config"
mkdir -p "$HOME/.local/bin" "${XDG_CONFIG_HOME:-$HOME/.config}/shotlabel"
chmod +x shotlabel
ln -sf "$ROOT/shotlabel" "$HOME/.local/bin/shotlabel"
CONF_FILE="${XDG_CONFIG_HOME:-$HOME/.config}/shotlabel/config"
[ -f "$CONF_FILE" ] || cp conf/shotlabel.conf.example "$CONF_FILE"

case ":$PATH:" in
    *":$HOME/.local/bin:"*) ;;
    *) echo
       echo "NOTE: $HOME/.local/bin is not on your PATH."
       echo "      add:  fish_add_path ~/.local/bin      (or export PATH=\"\$HOME/.local/bin:\$PATH\")" ;;
esac

echo
echo "done. set where your screenshots land, then try it:"
echo "  shotlabel set WATCH_DIRS=\"\$HOME/Pictures/Screenshots\""
echo "  shotlabel set STYLE=kebab          # optional: how names look"
echo "  shotlabel daemon                   # or: shotlabel test <some.png>"
echo
echo "using an API? shotlabel set BACKEND=api PROVIDER=openrouter && shotlabel key --save"
echo "config: $CONF_FILE      (shotlabel config | shotlabel set KEY=VALUE)"
