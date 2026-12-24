#!/bin/sh
# Runs once, as root, inside Cauta's new computer. Everything comes from Debian's own servers.
exec >>/var/log/cauta-setup.log 2>&1
set -eu
echo 'Acquire::http::Proxy "http://127.0.0.1:3128"; Acquire::https::Proxy "http://127.0.0.1:3128"; Acquire::Retries "5";' >/etc/apt/apt.conf.d/90cauta
printf 'http_proxy=http://127.0.0.1:3128\nhttps_proxy=http://127.0.0.1:3128\nHTTP_PROXY=http://127.0.0.1:3128\nHTTPS_PROXY=http://127.0.0.1:3128\nno_proxy=localhost,127.0.0.1\n' >>/etc/environment
timedatectl set-timezone "@zone@" || true
systemctl mask systemd-networkd-wait-online # there is no network card to wait for
systemctl daemon-reload
systemctl enable --now cauta-guest
sleep 1
export DEBIAN_FRONTEND=noninteractive
echo "Fetching the list of programs"; apt-get update -q
echo "Installing the desktop and the browser"
apt-get install -qy --no-install-recommends xvfb x11-utils dbus-x11 xfce4 xfce4-terminal thunar mousepad scrot xdotool wmctrl xclip chromium chromium-driver python3-selenium fonts-noto-core fonts-noto-color-emoji fonts-liberation adwaita-icon-theme
echo "Installing work programs"
apt-get install -qy --no-install-recommends git curl wget jq ripgrep unzip zip build-essential python3-venv python3-pip pipx nodejs npm libreoffice-writer libreoffice-calc libreoffice-impress python3-openpyxl python3-docx python3-pandas python3-matplotlib python3-bs4 python3-requests poppler-utils pandoc ffmpeg imagemagick sqlite3 geany ristretto
sh /opt/cauta/brave.sh || echo "Brave is not there; music then plays on the Mac"
systemctl enable --now cauta-desktop
install -d -o cauta -g cauta /home/cauta/outbox /home/cauta/work
apt-get clean
touch /etc/cloud/cloud-init.disabled # the setting up is over
# Quick starts: no setting up again, no menu, and a console that can be read on the Mac (console.log)
sed -i 's/^GRUB_TIMEOUT=.*/GRUB_TIMEOUT=0/; s/^GRUB_CMDLINE_LINUX="/&console=tty0 console=hvc0 cloud-init=disabled /' /etc/default/grub
update-grub
sync
touch /home/cauta/.ready
echo "Ready"
