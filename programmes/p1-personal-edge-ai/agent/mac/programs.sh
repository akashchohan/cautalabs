#!/usr/bin/env bash
# Copy the programs that run on this Mac into a folder: into Cauta.app when it is built, or, without a folder, to where
# the app looks for newer ones. No keys, no passwords, no recordings: only code and the sounds.
set -euo pipefail
agent="$(cd "$(dirname "$0")/.." && pwd)"
to="${1:-$HOME/Library/Application Support/Cauta/programs}"
mkdir -p "$to/mac" "$to/jetson"
rsync -a --delete --exclude __pycache__ --include '*.py' --include '*.sh' --include '*.lua' --include english.swift --include pyproject.toml --include uv.lock --include 'sounds/' --include 'sounds/**' --exclude '*' "$agent/mac/" "$to/mac/"
rsync -a "$agent/jetson/ears.py" "$agent/jetson/get-models.sh" "$to/jetson/"
[ -n "${1:-}" ] || date +%Y%m%d%H%M > "$to/version" # last, because the app starts again when it changes
