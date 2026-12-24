#!/bin/sh
# Brave, for music without adverts, and the loudspeaker. As root, inside Cauta's computer. From Brave's own server, as brave.com/linux says.
set -eu
export http_proxy=http://127.0.0.1:3128 https_proxy=http://127.0.0.1:3128 # the only way out
from=https://brave-browser-apt-release.s3.brave.com
curl -fsSLo /usr/share/keyrings/brave-browser-archive-keyring.gpg $from/brave-browser-archive-keyring.gpg
curl -fsSLo /etc/apt/sources.list.d/brave-browser-release.sources $from/brave-browser.sources
export DEBIAN_FRONTEND=noninteractive
apt-get update -q
apt-get install -qy --no-install-recommends brave-browser alsa-utils
echo 'SUBSYSTEM=="sound", GROUP="cauta", MODE="0660"' >/etc/udev/rules.d/90-cauta-sound.rules
udevadm control --reload
udevadm trigger --subsystem-match=sound
apt-get clean
mkdir -p /etc/brave/policies/managed # it tells Brave nothing about its use, and keeps quiet about its own offers
echo '{"BraveP3AEnabled": false, "BraveStatsPingEnabled": false, "BraveRewardsDisabled": true, "BraveWalletDisabled": true, "BraveVPNDisabled": true, "BraveAIChatEnabled": false, "PasswordManagerEnabled": false, "RestoreOnStartup": 5}' >/etc/brave/policies/managed/cauta.json
