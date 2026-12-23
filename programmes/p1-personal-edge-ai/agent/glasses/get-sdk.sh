#!/usr/bin/env bash
# Even Realities' own library for apps on the G2 (MIT licence, about 150 KB). It goes next to Cauta's page and not into git.
set -euo pipefail
cd "$(dirname "$0")"
version="${1:-0.0.16}"
work="$(mktemp -d)"
curl -fsSL "https://registry.npmjs.org/@evenrealities/even_hub_sdk/-/even_hub_sdk-$version.tgz" | tar -xz -C "$work"
cp "$work/package/dist/index.js" ../core/web/glasses/sdk.js
echo "The library $version is in core/web/glasses/sdk.js. Next: ./deploy.sh"
