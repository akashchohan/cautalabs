#!/usr/bin/env bash
# Mac control, started by Cauta.app. It needs no libraries, so the Python that comes with macOS will do.
set -euo pipefail
cd "$(dirname "$0")"
python="${UV_PROJECT_ENVIRONMENT:-.venv}/bin/python"
[ -x "$python" ] || python=/usr/bin/python3
exec "$python" helper.py
