#!/usr/bin/env bash
# Put Cauta's ears on a Jetson and start them. Run from the Mac, after setup-user.sh.
# The first run downloads about 720 MB: the speech model (662 MB, huggingface.co/csukuangfj2),
# the speech detector (0.6 MB, github.com/k2-fsa/sherpa-onnx) and uv with three libraries (PyPI).
set -euo pipefail
cd "$(dirname "$0")"
JETSON="${CAUTA_JETSON:-cauta@jetson}"
PI="${CAUTA_PI:-cauta@rasp5}"

rsync -a ears.py ears.service "$JETSON:ears/"
ssh "$JETSON" 'bash -s' <<'REMOTE'
set -euo pipefail
cd ~/ears && mkdir -p models ~/.config/systemd/user
[ -x ~/uv/bin/uv ] || python3 -m pip install --quiet --target ~/uv "uv==0.14.0"
[ -d .venv ] || ~/uv/bin/uv venv --quiet --python /usr/bin/python3 .venv
~/uv/bin/uv pip install --quiet --only-binary :all: --python .venv/bin/python "sherpa-onnx==2.0.4" "numpy==2.2.6"
from=https://huggingface.co/csukuangfj2/sherpa-onnx-nemotron-speech-streaming-en-0.6b-560ms-int8-2026-04-25/resolve/52056fdc070914a48dcd68b31b44d6a6f5b85902
get() { [ -s "models/$1" ] || { curl -fsSL --retry 3 -o "models/$1.part" "$2" && mv "models/$1.part" "models/$1"; }; }
get encoder.int8.onnx $from/encoder.int8.onnx & big=$!
for file in decoder.int8.onnx joiner.int8.onnx tokens.txt; do get $file $from/$file; done
get silero_vad.onnx https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/silero_vad.onnx
wait $big
printf '%s\n' "7d932213491ad355c6e5576705dc3494731a52af87d7a1b954559340147909d8  models/encoder.int8.onnx" "0be9702c2f427a2b6bb241d298e0d3836a558de1f5b9fd3018f1cce6e2b3fa98  models/decoder.int8.onnx" "a35eac38a22ebceb04d230ed7afe0d68f446ba6914a036b97f14fece95967e23  models/joiner.int8.onnx" | sha256sum --check --quiet
[ -f ~/.ssh/id_ed25519 ] || ssh-keygen -q -t ed25519 -N "" -C "cauta ears" -f ~/.ssh/id_ed25519
cp ears.service ~/.config/systemd/user/
REMOTE

# The Jetson's key can do one thing on the Pi: join the ears socket. No shell, no files.
key=$(ssh "$JETSON" 'cat ~/.ssh/id_ed25519.pub')
only='command="exec cauta/.venv/bin/python cauta/core/bridge.py .local/share/cauta/ears.sock",restrict'
ssh "$PI" "grep -qF '$key' ~/.ssh/authorized_keys || echo '$only $key' >> ~/.ssh/authorized_keys"
ssh-keyscan -t ed25519 rasp5 2> /dev/null | ssh "$JETSON" 'cat > ~/.ssh/known_hosts'
ssh "$JETSON" 'export XDG_RUNTIME_DIR=/run/user/$(id -u); systemctl --user daemon-reload; systemctl --user enable --quiet ears; systemctl --user restart ears; sleep 8; systemctl --user --no-pager --lines 5 status ears'
