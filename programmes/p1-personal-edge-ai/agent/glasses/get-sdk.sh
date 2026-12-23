#!/usr/bin/env bash
# Even Realities' own library for apps on the G2 (MIT licence, about 150 KB). It goes next to Cauta's page and not into git.
#   glasses/get-sdk.sh                                          downloads it
#   glasses/get-sdk.sh ~/other-app/node_modules/@evenrealities   takes it from another project of yours
set -euo pipefail
cd "$(dirname "$0")"
version=0.0.16
if [ -n "${1:-}" ]; then
  found="$1/even_hub_sdk"
else
  work="$(mktemp -d)"
  curl -fsSL "https://registry.npmjs.org/@evenrealities/even_hub_sdk/-/even_hub_sdk-$version.tgz" | tar -xz -C "$work"
  found="$work/package"
fi
grep -q "\"version\": \"$version\"" "$found/package.json" || { echo "Cauta is made for version $version, and this is another one."; exit 1; }
cp "$found/dist/index.js" ../core/web/glasses/sdk.js
echo "The library $version is in core/web/glasses/sdk.js. Next: ./deploy.sh"
