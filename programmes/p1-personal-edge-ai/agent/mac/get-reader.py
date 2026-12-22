"""Print where the careful speech recognition model is, after downloading it once (2.5 GB)."""

from huggingface_hub import snapshot_download

MODEL = {"repo_id": "mlx-community/Qwen3-ASR-1.7B-8bit", "revision": "a8379a2e2f9e313c9292cdf1af4055ab56d50d55"}
try:
    print(snapshot_download(**MODEL, local_files_only=True))
except Exception:
    print(snapshot_download(**MODEL))
