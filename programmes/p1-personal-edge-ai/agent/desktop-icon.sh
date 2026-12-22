#!/usr/bin/env bash
# Put a Cauta icon on the Pi's own desktop and in its menu. Run once, from the Mac. No sudo.
set -euo pipefail
cd "$(dirname "$0")"
DESKTOP_USER="${CAUTA_DESKTOP:-rasp5@rasp5}"

ssh "$DESKTOP_USER" 'mkdir -p ~/.local/share/icons ~/.local/share/applications && cat > ~/.local/share/icons/cauta.svg' < core/web/icon.svg
ssh "$DESKTOP_USER" 'bash -s' <<'REMOTE'
set -e
# On the Pi its own name points at itself, not at Tailscale, so the icon uses the address.
cat > ~/.local/share/applications/cauta.desktop <<ICON
[Desktop Entry]
Type=Application
Name=Cauta
Comment=Open Cauta
Exec=chromium --app=http://$(tailscale ip -4):8420 --start-maximized --autoplay-policy=no-user-gesture-required
Icon=$HOME/.local/share/icons/cauta.svg
Categories=Utility;
Terminal=false
ICON
# A link to the menu entry, like the Pi's own icons, so it opens without asking "execute?".
rm -f ~/Desktop/cauta.desktop
cat > ~/Desktop/cauta.desktop <<ICON
[Desktop Entry]
Type=Link
Name=Cauta
Icon=$HOME/.local/share/icons/cauta.svg
URL=$HOME/.local/share/applications/cauta.desktop
ICON
echo "Cauta is on the desktop."
REMOTE
