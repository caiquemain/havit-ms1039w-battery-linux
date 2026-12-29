#!/usr/bin/env bash
set -euo pipefail

INSTALL_DIR="$HOME/.local/share/havit-ms1039w-battery"
BIN_LINK="$HOME/.local/bin/havit-battery"
AUTOSTART_DIR="$HOME/.config/autostart"

pkill -f "havit.*battery.*tray_app.py" 2>/dev/null || true
rm -rf "$INSTALL_DIR"
rm -f "$BIN_LINK" "$AUTOSTART_DIR/havit-ms1039w-battery.desktop" "$AUTOSTART_DIR/havit-mouse-battery.desktop"

echo "Uninstalled Havit MS1039W battery monitor."
echo "If you installed udev rules, remove them with:"
echo "  sudo rm -f /etc/udev/rules.d/99-havit-ms1039w.rules && sudo udevadm control --reload-rules"
