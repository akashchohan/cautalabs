#!/usr/bin/env bash
# Put Cauta's ears on a Jetson and start them. Run from the Mac, after setup-user.sh.
# The first run downloads about 750 MB: four models (see get-models.sh) and uv with a few libraries (PyPI).
set -euo pipefail
cd "$(dirname "$0")"
JETSON="${CAUTA_JETSON:-cauta@jetson}"
PI="${CAUTA_PI:-cauta@rasp5}"

rsync -a ears.py echo.py tune.py ears.service get-models.sh "$JETSON:ears/"
ssh "$JETSON" 'bash -s' <<'REMOTE'
set -euo pipefail
cd ~/ears && mkdir -p ~/.config/systemd/user
[ -x ~/uv/bin/uv ] || python3 -m pip install --quiet --target ~/uv "uv==0.14.0"
[ -d .venv ] || ~/uv/bin/uv venv --quiet --python /usr/bin/python3 .venv
~/uv/bin/uv pip install --quiet --only-binary :all: --python .venv/bin/python "sherpa-onnx==2.0.4" "numpy==2.2.6" "onnxruntime==1.23.2"
./get-models.sh models
[ -f ~/.ssh/id_ed25519 ] || ssh-keygen -q -t ed25519 -N "" -C "cauta ears" -f ~/.ssh/id_ed25519
cp ears.service ~/.config/systemd/user/
REMOTE

# The Jetson's key can do one thing on the Pi: join the ears socket. No shell, no files.
key=$(ssh "$JETSON" 'cat ~/.ssh/id_ed25519.pub')
only='command="exec cauta/.venv/bin/python cauta/core/bridge.py .local/share/cauta/ears.sock",restrict'
ssh "$PI" "grep -qF '$key' ~/.ssh/authorized_keys || echo '$only $key' >> ~/.ssh/authorized_keys"
ssh-keyscan -t ed25519 rasp5 2> /dev/null | ssh "$JETSON" 'cat > ~/.ssh/known_hosts'
ssh "$JETSON" 'export XDG_RUNTIME_DIR=/run/user/$(id -u); systemctl --user daemon-reload; systemctl --user enable --quiet ears; systemctl --user restart ears; sleep 8; systemctl --user --no-pager --lines 5 status ears'
