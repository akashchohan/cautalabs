#!/bin/bash
# Double-click this on the Mac, then plug the pendant in. It puts Cauta on it, tries every part and connects it.
cd "$(dirname "$0")"
busy=$HOME/Library/Caches/Cauta/ear.busy
trap 'rm -f "$busy"' EXIT
echo; echo "  Cauta's pendant"; echo
echo "  Plug the pendant into this Mac with a USB-C cable that carries data."
echo "  If it was charging without a picture, that is fine too."; echo
port=$(python3 try_board.py wait) || exit 1
echo "  Found a board. If this is NOT the pendant, pull it out now (10 seconds)."; echo
sleep 10
./flash.sh "$port" || { echo; echo "  That did not work. Nothing is broken: hold the BOOT key while you plug it in, then start this again."; read -r -p "  Press Return to close. "; exit 1; }
echo; echo "  Cauta is on it. Now its parts:"; echo
sleep 4
if python3 try_board.py; then echo; echo "  Everything works."; else echo; echo "  Not everything answered. Copy these lines to Claude."; fi
log=$HOME/Library/Logs/com.cauta.helper.log
before=$(grep -c "The pendant is on the cable" "$log" 2>/dev/null)
rm -f "$busy"
echo; echo "  Connecting it to Cauta…"
for _ in $(seq 30); do
  [ "$(grep -c "The pendant is on the cable" "$log" 2>/dev/null)" -gt "${before:-0}" ] && { echo "  Connected. Hold a finger on the screen and speak."; ok=1; break; }
  sleep 1
done
[ -n "$ok" ] || echo "  Cauta on this Mac has not found it yet. Is the Cauta app open?"
echo; read -r -p "  Press Return to close. "
