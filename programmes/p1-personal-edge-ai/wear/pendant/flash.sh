#!/bin/bash
# Build the pendant's program and put it on the board. The Cauta Ear on another cable is left alone.
#   ./flash.sh build     only build, no board needed
#   ./flash.sh           build, find the board, keep a copy of what was on it (once), write
set -euo pipefail
cd "$(dirname "$0")"
A=${ARDUINO_CLI:-"/Applications/Arduino IDE.app/Contents/Resources/app/lib/backend/resources/arduino-cli"}
T=${ESPTOOL:-$(ls "$HOME"/Library/Arduino15/packages/esp32/tools/esptool_py/*/esptool | tail -1)}
BOARD=esp32:esp32:esp32s3:CDCOnBoot=cdc,FlashSize=16M,FlashMode=dio,PartitionScheme=app3M_fat9M_16MB,PSRAM=opi
build=$HOME/Library/Caches/Cauta/pendant
echo "Building"
"$A" compile --warnings default --fqbn $BOARD --build-path "$build" . 2>&1 | grep -E "error|warning: |program storage|dynamic memory" | grep -v "/packages/" || true
[ -f "$build/pendant.ino.merged.bin" ] && [ "$build/pendant.ino.merged.bin" -nt pendant.ino ] || { echo "It did not build"; exit 1; }
[ "${1:-}" = "build" ] && exit
port=${1:-$(python3 try_board.py find)}
[ -n "$port" ] || { echo "No pendant found. Connect it with a cable that carries data. Still nothing: hold BOOT while you plug it in."; exit 1; }
busy=$HOME/Library/Caches/Cauta/ear.busy; mkdir -p "$(dirname "$busy")"
(while :; do touch "$busy"; sleep 20; done) >/dev/null 2>&1 & keep=$!; disown # Cauta lets go of the cables
trap 'kill $keep 2>/dev/null; rm -f "$busy"' EXIT
sleep 1
size=$("$T" --port "$port" flash-id 2>&1) || { echo "$size" | tail -3; echo "The board does not answer. Hold BOOT while you plug it in, then try again."; exit 1; }
[[ $size == *16MB* ]] || { echo "The board on $port is not a pendant (it has no 16 MB). Nothing was written."; exit 1; }
first="$HOME/Library/Application Support/Cauta/pendant-as-it-came.bin"
if [ ! -f "$first" ]; then
  echo "Keeping a copy of the program it came with (about a minute, only this once)"
  mkdir -p "$(dirname "$first")"; sleep 3
  "$T" --port "$port" --baud 921600 read-flash 0 0x1000000 "$first.part" >/dev/null
  mv "$first.part" "$first"
fi
sleep 3 # it starts again after each step
echo "Writing to $port"
"$A" upload --fqbn $BOARD --input-dir "$build" --port "$port" | tail -1
