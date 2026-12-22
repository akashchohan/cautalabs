#!/usr/bin/env bash
# Start a Cauta program by itself whenever you log in to this Mac.
#   ./start-at-login.sh voice        turn it on    (the natural voice)
#   ./start-at-login.sh helper       turn it on    (Mac control)
#   ./start-at-login.sh ears         turn it on    (speech to text)
#   ./start-at-login.sh voice off    turn it off
set -euo pipefail
cd "$(dirname "$0")"
case "${1:-}" in
  voice) run="<string>/bin/bash</string><string>$PWD/voice.sh</string>" ;;
  ears) run="<string>/bin/bash</string><string>$PWD/ears.sh</string>" ;;
  helper) run="<string>/usr/bin/python3</string><string>$PWD/helper.py</string>" ;;
  *) echo "Use: ./start-at-login.sh voice|ears|helper [off]"; exit 1 ;;
esac
name="com.cauta.$1"
file="$HOME/Library/LaunchAgents/$name.plist"
launchctl bootout "gui/$UID/$name" 2>/dev/null || true
if [ "${2:-}" = off ]; then rm -f "$file"; echo "$name is off."; exit; fi
cat > "$file" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>$name</string>
  <key>ProgramArguments</key><array>$run</array>
  <key>EnvironmentVariables</key><dict><key>PATH</key><string>$(dirname "$(command -v uv)"):/usr/bin:/bin:/usr/sbin:/sbin</string></dict>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
  <key>ThrottleInterval</key><integer>20</integer>
  <key>StandardErrorPath</key><string>$HOME/Library/Logs/$name.log</string>
</dict></plist>
PLIST
plutil -lint -s "$file"
for _ in 1 2 3 4 5; do launchctl bootstrap "gui/$UID" "$file" 2>/dev/null && break; sleep 1; done
launchctl print "gui/$UID/$name" > /dev/null && echo "$name is on, and starts at every login."
