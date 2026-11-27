#!/usr/bin/env bash
# one.sh <tag> <model> <mmproj> <image> <max-side> [extra llama args...]
set -u
cd "$(dirname "$0")"
TAG=$1; M=$2; MP=$3; IMG=$4; SIDE=$5; shift 5
PROMPT='Write a short descriptive title for this screenshot in 3 to 6 words, in title case, with no punctuation. Name the app if you can tell. Reply with only the title.'
small=tmp/$(basename "$IMG" .png)-$SIDE.png
[ -f "$small" ] || magick "$IMG" -resize "${SIDE}x${SIDE}>" -strip "$small"
s=$(date +%s.%N)
./cpu/llama-mtmd-cli -m "$M" --mmproj "$MP" --image "$small" -p "$PROMPT" \
    -n 40 --temp 0 -t 8 --no-warmup "$@" > tmp/one.out 2> tmp/one.err
e=$(date +%s.%N)
printf '[%s %spx] %.1fs -> %s\n' "$TAG" "$SIDE" "$(awk -v a="$s" -v b="$e" 'BEGIN{print b-a}')" \
    "$(tr -d '\r' < tmp/one.out | awk 'NF' | tr '\n' ' ')"
grep -E 'encoding mtmd batch encoding done|n_tokens' tmp/one.err | tail -2
