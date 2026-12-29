#!/usr/bin/env bash
set -euo pipefail

SRC_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
INSTALL_DIR="$HOME/.local/share/havit-ms1039w-battery"
BIN_DIR="$HOME/.local/bin"
AUTOSTART_DIR="$HOME/.config/autostart"
DESKTOP_FILE="$AUTOSTART_DIR/havit-ms1039w-battery.desktop"

INSTALL_UDEV=false
for arg in "$@"; do
    case "$arg" in
        --udev) INSTALL_UDEV=true ;;
        -h|--help)
            echo "Usage: ./install.sh [--udev]"
            echo "  --udev   Install /etc/udev/rules.d/99-havit-ms1039w.rules (uses sudo)"
            exit 0
            ;;
    esac
done

export XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}"
export DBUS_SESSION_BUS_ADDRESS="${DBUS_SESSION_BUS_ADDRESS:-unix:path=$XDG_RUNTIME_DIR/bus}"

mkdir -p "$INSTALL_DIR" "$BIN_DIR" "$AUTOSTART_DIR"
cp "$SRC_DIR/havit_battery.py" "$SRC_DIR/tray_app.py" "$SRC_DIR/generate_icons.py" "$INSTALL_DIR/"
chmod +x "$INSTALL_DIR/havit_battery.py" "$INSTALL_DIR/tray_app.py" "$INSTALL_DIR/generate_icons.py"

python3 "$INSTALL_DIR/generate_icons.py"
ln -sf "$INSTALL_DIR/havit_battery.py" "$BIN_DIR/havit-battery"

# Clean up legacy autostart filename if present
rm -f "$AUTOSTART_DIR/havit-mouse-battery.desktop"

cat > "$DESKTOP_FILE" <<EOF
[Desktop Entry]
Type=Application
Name=Havit MS1039W Battery
Comment=System tray battery indicator for the Havit MS1039W wireless mouse
Exec=/usr/bin/python3 $INSTALL_DIR/tray_app.py
Icon=$INSTALL_DIR/icons/mouse-battery-full.svg
Terminal=false
Categories=Utility;
X-GNOME-Autostart-enabled=true
EOF

if [ "$INSTALL_UDEV" = true ]; then
    sudo cp "$SRC_DIR/udev/99-havit-ms1039w.rules" /etc/udev/rules.d/99-havit-ms1039w.rules
    sudo udevadm control --reload-rules
    sudo udevadm trigger
    echo "Installed udev rules to /etc/udev/rules.d/99-havit-ms1039w.rules"
fi

# Stop any running instance (including legacy paths)
pkill -f "havit.*battery.*tray_app.py" 2>/dev/null || true
sleep 0.3

setsid /usr/bin/python3 "$INSTALL_DIR/tray_app.py" </dev/null >/tmp/havit-ms1039w-battery.log 2>&1 &
PID=$!
sleep 1

if kill -0 "$PID" 2>/dev/null; then
    echo "Installed to $INSTALL_DIR"
    echo "CLI command: $BIN_DIR/havit-battery"
    echo "Autostart:   $DESKTOP_FILE"
    echo "Tray daemon running (PID $PID)."
else
    echo "Error starting tray_app.py. Log:"
    cat /tmp/havit-ms1039w-battery.log || true
    exit 1
fi
