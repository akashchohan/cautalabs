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
