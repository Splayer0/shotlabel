#!/bin/sh
# fetch candidate VLM models for the screenshot-naming bench
set -e
mkdir -p "$(dirname "$0")/models"; cd "$(dirname "$0")/models"
B=https://huggingface.co
fetch() { curl -sL --fail -o "$2" "$B/$1"; echo "done $2 $(du -h "$2" | cut -f1)"; }

fetch ggml-org/SmolVLM-256M-Instruct-GGUF/resolve/main/SmolVLM-256M-Instruct-Q8_0.gguf SmolVLM-256M-Q8.gguf &
fetch ggml-org/SmolVLM-256M-Instruct-GGUF/resolve/main/mmproj-SmolVLM-256M-Instruct-Q8_0.gguf mmproj-SmolVLM-256M-Q8.gguf &
fetch ggml-org/SmolVLM2-500M-Video-Instruct-GGUF/resolve/main/SmolVLM2-500M-Video-Instruct-Q8_0.gguf SmolVLM2-500M-Q8.gguf &
fetch ggml-org/SmolVLM2-500M-Video-Instruct-GGUF/resolve/main/mmproj-SmolVLM2-500M-Video-Instruct-Q8_0.gguf mmproj-SmolVLM2-500M-Q8.gguf &
fetch unsloth/Qwen3-VL-2B-Instruct-GGUF/resolve/main/Qwen3-VL-2B-Instruct-IQ4_XS.gguf Qwen3VL-2B-IQ4XS.gguf &
fetch unsloth/Qwen3-VL-2B-Instruct-GGUF/resolve/main/mmproj-F16.gguf mmproj-Qwen3VL-2B-F16.gguf &
fetch ggml-org/moondream2-20250414-GGUF/resolve/main/moondream2-text-model-f16_ct-vicuna.gguf moondream2-text-f16.gguf &
fetch ggml-org/moondream2-20250414-GGUF/resolve/main/moondream2-mmproj-f16-20250414.gguf mmproj-moondream2-f16.gguf &
wait
ls -la
