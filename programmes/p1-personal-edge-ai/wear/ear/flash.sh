#!/bin/bash
# Put the program on the board: the USB-C of the XIAO (the small module), not the one next to RST.
set -euo pipefail
cd "$(dirname "$0")"
A=${ARDUINO_CLI:-"/Applications/Arduino IDE.app/Contents/Resources/app/lib/backend/resources/arduino-cli"}
build=$HOME/Library/Caches/Cauta/ear
echo "1. Building"
"$A" compile --fqbn esp32:esp32:XIAO_ESP32S3:PSRAM=opi --build-path "$build" . | grep "program storage"
[ "${1:-}" = "build" ] && exit
port=${1:-$(ls /dev/cu.usbmodem* 2>/dev/null | head -1)}
[ -n "$port" ] || { echo "No board found. Connect the XIAO's own USB-C with a cable that carries data. Still nothing: hold B (boot), press R (reset), let go of B."; exit 1; }
busy=$HOME/Library/Caches/Cauta/ear.busy; mkdir -p "${busy%/*}"; touch "$busy"; trap 'rm -f "$busy"' EXIT; sleep 1 # Cauta lets go of the cable
echo "2. Writing to $port"
"$A" upload --fqbn esp32:esp32:XIAO_ESP32S3:PSRAM=opi --input-dir "$build" --port "$port" | tail -1
echo "Done. Now: python3 try_board.py"
