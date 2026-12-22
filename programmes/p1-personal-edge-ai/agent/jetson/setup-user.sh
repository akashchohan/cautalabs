#!/usr/bin/env bash
# Run on a Jetson with sudo, once: makes a separate "cauta" user without sudo and without a password,
# as on the Pi. Only this Mac's key can log in as cauta. Use:  sudo bash setup-user.sh mac-key.pub
set -euo pipefail
key="$1"
ssh-keygen -l -f "$key" > /dev/null # stops here if it is not a key
id cauta > /dev/null 2>&1 || adduser --quiet --disabled-password --gecos "" cauta
install -d -m 700 -o cauta -g cauta /home/cauta/.ssh
install -m 600 -o cauta -g cauta "$key" /home/cauta/.ssh/authorized_keys
loginctl enable-linger cauta # its programs start with the Jetson, without anyone logging in
echo "The cauta user is ready."
