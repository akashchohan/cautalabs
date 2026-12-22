#!/usr/bin/env bash
# Set up the Pi's own desktop: a Cauta icon, a "Switch user" icon, and a check at login that the
# top bar and wallpaper are there. Run once, from the Mac. No sudo.
set -euo pipefail
cd "$(dirname "$0")"
DESKTOP_USER="${CAUTA_DESKTOP:-rasp5@rasp5}"

ssh "$DESKTOP_USER" 'mkdir -p ~/.local/share/icons ~/.local/share/applications && cat > ~/.local/share/icons/cauta.svg' < core/web/icon.svg
ssh "$DESKTOP_USER" 'bash -s' <<'REMOTE'
set -e
# On the Pi its own name points at itself, not at Tailscale, so the icon uses the address.
# Browsers allow a microphone only on secure pages. The last option trusts this one address, which
# never leaves the Pi here.
cat > ~/.local/share/applications/cauta.desktop <<ICON
[Desktop Entry]
Type=Application
Name=Cauta
Comment=Open Cauta
Exec=chromium --app=http://$(tailscale ip -4):8420 --start-maximized --autoplay-policy=no-user-gesture-required --unsafely-treat-insecure-origin-as-secure=http://$(tailscale ip -4):8420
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
# The Pi's own Logout window. Log out there to pick another user.
cat > ~/Desktop/switch-user.desktop <<ICON
[Desktop Entry]
Type=Link
Name=Switch user
Icon=system-users
URL=/usr/share/applications/pishutdown.desktop
ICON
# The Pi starts its top bar and wallpaper at login, but after a user switch one of them may be
# missing. This looks 8 seconds after login and starts whichever is not there.
mkdir -p ~/.config/labwc
touch ~/.config/labwc/autostart
if ! grep -q "Added by Cauta" ~/.config/labwc/autostart; then
  cat >> ~/.config/labwc/autostart <<'CHECK'
# Added by Cauta: bring back the top bar and wallpaper if they are missing.
(sleep 8
pgrep -u "$USER" -x wf-panel-pi >/dev/null || setsid -f /usr/bin/wf-panel-pi >/dev/null 2>&1
pgrep -u "$USER" -f "pcmanfm --desktop" >/dev/null || setsid -f /usr/bin/pcmanfm-pi >/dev/null 2>&1) &
CHECK
fi
echo "Cauta is on the desktop."
REMOTE
