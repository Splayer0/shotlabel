#!/usr/bin/env bash
# bench.sh — run a candidate VLM over the test screenshots and record
# wall time, peak RSS and the produced caption.
#   usage: ./bench.sh <model-tag> <model.gguf> <mmproj.gguf> [max-side-px]
set -u
cd "$(dirname "$0")"
TAG="$1"; MODEL="$2"; MMPROJ="$3"; SIDE="${4:-960}"
BIN=./cpu/llama-mtmd-cli
PROMPT='Write a short descriptive title for this screenshot in 3 to 6 words, in title case, with no punctuation. Describe what is on screen (app, page, subject). Reply with only the title.'
OUT=results/$TAG-$SIDE.tsv
mkdir -p results tmp
[ -f "$OUT" ] || printf 'image\tsec\tmaxrss_mb\toutput\n' > "$OUT"

for img in testimg/*.png; do
  base=$(basename "$img" .png)
  small=tmp/${base}-${SIDE}.png
  [ -f "$small" ] || magick "$img" -resize "${SIDE}x${SIDE}>" -strip "$small"
  raw=tmp/${TAG}-${base}.txt
  start=$(date +%s.%N)
  "$BIN" -m "$MODEL" --mmproj "$MMPROJ" --image "$small" \
      -p "$PROMPT" -n 40 --temp 0 -t 8 --no-warmup \
      > "$raw" 2>tmp/err-${TAG}-${base}.txt &
  pid=$!
  peak=0
  while kill -0 $pid 2>/dev/null; do
    hwm=$(awk '/VmHWM/{print int($2/1024)}' /proc/$pid/status 2>/dev/null)
    [ -n "$hwm" ] && [ "$hwm" -gt "$peak" ] && peak=$hwm
    sleep 0.05
  done
  wait $pid; rc=$?
  end=$(date +%s.%N)
  secs=$(awk -v a="$start" -v b="$end" 'BEGIN{printf "%.2f", b-a}')
  out=$(tr -d '\r' < "$raw" | grep -v '^$' | tail -n 4 | tr '\n' ' ' | sed 's/  */ /g')
  printf '%s\t%s\t%s\t%s\n' "$base" "$secs" "$peak" "$out" >> "$OUT"
  echo "[$TAG $SIDE] ${base} ${secs}s ${peak}MB rc=$rc -> ${out}"
done
