#!/bin/bash
# Sound through the board's packing and the app's unpacking, on the Mac. No board needed.
set -euo pipefail
cd "$(dirname "$0")"; work=$(mktemp -d); trap 'rm -rf "$work"' EXIT
clang++ -std=c++17 -O2 -o "$work/pack" ear_test.cpp
swiftc -O -o "$work/unpack" main.swift ../../../agent/phone/Cauta/EarSound.swift
say -v Daniel -o "$work/a.wav" --data-format=LEI16@16000 "What is the weather going to be like tomorrow afternoon?"
tail -c +4097 "$work/a.wav" > "$work/a.raw"
for every in 1 3; do for how in all lose; do
  "$work/pack" "$work/a.raw" "$work/p" $every; echo -n "clock x$every, $how: "; "$work/unpack" "$work/p" "$work/a.raw" "$work/b.raw" $how
  [ -n "${1:-}" ] && cp "$work/b.raw" "$1/ear-$every-$how.raw"
done; done
# 20 seconds of a quiet room with the sentence in the middle, as while Cauta waits for its name
python3 - "$work" <<'P'
import random, struct, sys
raw = open(f"{sys.argv[1]}/a.raw", "rb").read(); voice = [v // 3 for v in struct.unpack(f"<{len(raw)//2}h", raw)]
wave = [0] * 160000 + voice + [0] * 160000
open(f"{sys.argv[1]}/room.raw", "wb").write(struct.pack(f"<{len(wave)}h", *(max(-32768, min(32767, v + round(random.gauss(0, 14)))) for v in wave)))
P
"$work/pack" "$work/room.raw" "$work/p" 1 save; "$work/unpack" "$work/p" "$work/room.raw" "$work/b.raw" all
[ -n "${1:-}" ] && cp "$work/b.raw" "$1/ear-room.raw" || true
