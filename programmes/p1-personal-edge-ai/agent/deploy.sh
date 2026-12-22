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
step "3. Copy the code" rsync -az --delete --exclude __pycache__ core pyproject.toml uv.lock "$PI:$DEST/"
step "4. Build Python and the libraries" ssh "$PI" "cd $DEST && ~/.local/bin/uv sync --locked --no-dev --quiet"
echo "Done. Cauta's code is in ~/$DEST on $PI."
