#!/usr/bin/env bash
# Copy Cauta's code from the Mac to the Pi and build its Python there (D-020).
# Only the files named below are ever copied: no secrets, no .venv, no recordings.
# --delete works only inside core/, so nothing else on the Pi can be removed.
set -euo pipefail
cd "$(dirname "$0")"

PI="${CAUTA_PI:-cauta@rasp5}"
DEST="cauta" # a folder in the cauta user's home: /home/cauta/cauta
TIMEFORMAT="  %1R s"

step() {
  echo "$1"
  shift
  time "$@"
}

step "1. Check the library list is up to date" uv lock --check --quiet
step "2. Make the folder on the Pi" ssh "$PI" "mkdir -p $DEST"
step "3. Copy the code" rsync -az --delete --exclude __pycache__ core pyproject.toml uv.lock cauta.service "$PI:$DEST/"
step "4. Build Python and the libraries" ssh "$PI" "cd $DEST && ~/.local/bin/uv sync --locked --no-dev --quiet"

# cauta may stop its own program without sudo; systemd then starts the new code.
restart='
old=$(systemctl show -p MainPID --value cauta)
if [ "$old" = 0 ]; then echo "  Cauta is not running as a service, so nothing to restart."; exit 0; fi
kill -INT "$old"
for _ in $(seq 100); do
  new=$(systemctl show -p MainPID --value cauta)
  if [ "$new" != 0 ] && [ "$new" != "$old" ] && curl -s -o /dev/null "http://$(tailscale ip -4):8420/login"; then exit 0; fi
  sleep 0.2
done
echo "  Cauta did not come back. Look with: systemctl status cauta"; exit 1'
step "5. Restart Cauta" ssh "$PI" "$restart"
[ -d "$HOME/Library/Application Support/Cauta" ] && step "6. Give Cauta.app on this Mac the new programs" mac/programs.sh
echo "Done. Cauta's code is in ~/$DEST on $PI."
