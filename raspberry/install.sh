#!/bin/bash
# Makes the slideshow start when this Raspberry Pi starts. Run as the normal user:
#   ./raspberry/install.sh
# Needs Raspberry Pi OS with desktop.
set -euo pipefail

if [ "$EUID" -eq 0 ]; then
  echo "Run this as your normal user, not with sudo." >&2
  exit 1
fi
if ! command -v raspi-config >/dev/null; then
  echo "raspi-config not found: this script is for Raspberry Pi OS." >&2
  exit 1
fi

kiosk="$(cd "$(dirname "$0")" && pwd)/kiosk.sh"

if ! command -v chromium >/dev/null && ! command -v chromium-browser >/dev/null; then
  sudo apt-get update
  sudo apt-get install -y chromium
fi

sudo raspi-config nonint do_boot_behaviour B4 # log in to the desktop automatically
sudo raspi-config nonint do_blanking 1        # 1 = never blank the screen

mkdir -p ~/.config/autostart
cat > ~/.config/autostart/presenter.desktop <<END
[Desktop Entry]
Type=Application
Name=Presenter
Exec=systemd-cat -t presenter "$kiosk"
END

echo "Done. Start the slideshow with: sudo reboot"
