#!/usr/bin/env bash
# Make the file for the Even Hub: dist/cauta.ehpk. Your Pi's address goes into it, so neither is in git.
#   glasses/pack.sh http://my-pi:8420                                          plain http is fine: Tailscale encrypts the line
#   glasses/pack.sh http://my-pi:8420 ~/other-app/node_modules/@evenrealities   with the evenhub program of another project of yours
# Then you: evenhub login, create or upload dist/cauta.ehpk (see README.md)
set -euo pipefail
cd "$(dirname "$0")/.."
pi="${1:?Give the address of your Pi, such as http://my-pi:8420}"
evenhub=(npx --yes @evenrealities/evenhub-cli@0.3.1); [ -n "${2:-}" ] && evenhub=(node "$2/evenhub-cli/main.js")
[ -f core/web/glasses/sdk.js ] || { echo "First run glasses/get-sdk.sh"; exit 1; }
build="$(mktemp -d)"
cp core/web/glasses/{index.html,app.js,keep.js,way.js,draw.js,day.js,sdk.js} "$build/"
python3 - "$pi" "$build" <<'PY'
import json, pathlib, sys
pi, build = sys.argv[1].rstrip("/"), pathlib.Path(sys.argv[2])
app = json.loads(pathlib.Path("glasses/app.json").read_text())
app["permissions"][0]["whitelist"] = [pi, pi.replace("http", "ws", 1)]
(build.parent / f"{build.name}.json").write_text(json.dumps(app, indent=2))
page = build / "app.js"
page.write_text(page.read_text().replace('location.origin : "")', f'location.origin : "{pi}")', 1))
PY
mkdir -p dist
"${evenhub[@]}" pack "$build.json" "$build" -o dist/cauta.ehpk
echo "Made dist/cauta.ehpk"
