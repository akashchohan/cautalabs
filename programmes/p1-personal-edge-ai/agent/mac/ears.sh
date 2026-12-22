#!/usr/bin/env bash
# Cauta's ears on this Mac: the same program as on the Jetson, about three times quicker here.
# The first run downloads about 3.2 GB of models from Hugging Face and GitHub.
set -euo pipefail
cd "$(dirname "$0")"
export CAUTA_EARS_MODELS="$HOME/Library/Application Support/Cauta/ears"
export CAUTA_EARS_SOCKET=".local/share/cauta/ears-mac.sock"
python="$HOME/Library/Application Support/Cauta/ears-python"
[ -x "$python/bin/python" ] || { uv venv --quiet --python 3.12 "$python" && uv pip install --quiet --python "$python/bin/python" --only-binary :all: "sherpa-onnx==2.0.4" "numpy==2.2.6" "onnxruntime==1.32.0"; }
# The careful reader, Qwen3-ASR 1.7B (Apache 2.0). Without it the ears still work, a little less exactly.
"$python/bin/python" -c "import mlx_audio" 2> /dev/null || uv pip install --quiet --python "$python/bin/python" --only-binary :all: "mlx-audio==0.6.13" "numpy==2.2.6"
CAUTA_EARS_READER=$("$python/bin/python" get-reader.py || true)
export CAUTA_EARS_READER HF_HUB_OFFLINE=1
../jetson/get-models.sh "$CAUTA_EARS_MODELS"
exec "$python/bin/python" ../jetson/ears.py
