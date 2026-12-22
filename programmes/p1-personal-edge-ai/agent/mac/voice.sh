#!/usr/bin/env bash
# Start Cauta's natural voice on this Mac. Leave it running; it reconnects to the Pi by itself.
# The first start downloads the voice, 3.0 GB, from huggingface.co/mlx-community/chatterbox-turbo-fp16.
set -euo pipefail
cd "$(dirname "$0")"
uv sync --locked --quiet
export TQDM_DISABLE=1 # no progress bars
# Once the voice is on this Mac, never ask the internet again.
if compgen -G "$HOME/.cache/huggingface/hub/models--mlx-community--chatterbox-turbo-fp16/snapshots/*/model.safetensors" > /dev/null; then
  export HF_HUB_OFFLINE=1
fi
exec "${UV_PROJECT_ENVIRONMENT:-.venv}/bin/python" voice.py
