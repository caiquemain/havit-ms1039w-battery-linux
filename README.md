# Havit MS1039W Battery Monitor for Linux

[Leia em Português (PT-BR)](README.pt-BR.md)

Lightweight, zero-dependency Linux system tray battery indicator and CLI for the **Havit MS1039W** wireless gaming mouse (and other compatible Telink `248A:5B2F` / `248A:5B2E` wireless mice).

## Features

- **Native system tray icon** via `org.kde.StatusNotifierItem` (`Gio` D-Bus) — works out of the box on Ubuntu GNOME (`ubuntu-appindicators`), KDE Plasma, XFCE, and Waybar/Hyprland trays without extra `pip` or `apt` packages.
- **Clean percentage-first tray display**: color-coded mouse icon (7 states, including charging `⚡`) with live percentage text next to it — no cluttered battery bar.
- **Estimated charging time (ETA)**: starts from a 500 mAh hardware baseline and automatically refines using the real measured charge rate as the battery rises.
- **Sleep-aware**: preserves the last known battery reading while the mouse is asleep instead of flashing `0%`.
- **Desktop notifications** (`notify-send`):
  - Warning at **20%** and critical alert at **10%** (with hysteresis so alerts don't spam).
  - Subtle notification when plugged in for charging.
- **Automatic locale detection** (English & Portuguese).
- **CLI & Waybar/Polybar JSON output** (`havit-battery --json`).

## Requirements

- Linux with Python 3.9+ and `python3-gi` (pre-installed on Ubuntu, Fedora, and most desktop distributions).
- `notify-send` (`libnotify-bin`) for desktop notifications.
- A StatusNotifierItem tray (enabled by default on Ubuntu GNOME, KDE Plasma, etc.).

## Installation

```bash
git clone https://github.com/caiquemain/havit-ms1039w-battery-linux.git
cd havit-ms1039w-battery-linux
./install.sh --udev
```

What `install.sh` does:
1. Installs the app and generated SVG icons to `~/.local/share/havit-ms1039w-battery/`.
2. Creates a CLI symlink at `~/.local/bin/havit-battery`.
3. Adds an autostart entry at `~/.config/autostart/havit-ms1039w-battery.desktop`.
4. With `--udev`, installs `udev/99-havit-ms1039w.rules` so your user can read both the 2.4GHz dongle (`248a:5b2f`) and the wired USB-C charging interface (`248a:5b2e`) without `sudo`.
5. Starts the tray indicator immediately in the background.

If you prefer installing the `udev` rule manually:

```bash
sudo cp udev/99-havit-ms1039w.rules /etc/udev/rules.d/
sudo udevadm control --reload-rules && sudo udevadm trigger
```

*(Unplug and replug the dongle/USB-C cable once after installing the udev rule.)*

## CLI Usage

```bash
havit-battery          # Human-readable output (e.g. 84% [2.4GHz])
havit-battery --json   # JSON output for Waybar / Polybar / scripts
havit-battery --debug  # Raw HID report diagnostics
```

### Example Waybar module

```json
"custom/mouse-battery": {
    "exec": "~/.local/bin/havit-battery --json",
    "return-type": "json",
    "interval": 30,
    "format": "󰍽 {}"
}
```

## Uninstall

```bash
./uninstall.sh
```

## Hardware & Protocol Notes

The **Havit MS1039W** uses a Telink wireless SoC exposing:
- **2.4GHz Wireless Dongle:** `248a:5b2f`
- **Wired USB-C Mode:** `248a:5b2e`

Battery status is queried via Linux `hidraw` ioctls (`HIDIOCSFEATURE` / `HIDIOCGFEATURE`) on the vendor-defined HID interface (`Usage Page 0xFF00`, Feature Report ID `0x0C`, 33 bytes):
1. Send handshake packet: `0C 01 F0 00 <seq> 01 01 FF ...`
2. Send battery query packet: `0C 01 20 00 <seq> 00 00 ...`
3. Read Feature Report `0x0C`: byte `0x12` (index `18`) holds the battery percentage (`1–100`), and byte `0x13` (index `19`) reports the charging flag.

Because several OEM wireless mice share the same Telink `248A:5B2F` / `248A:5B2E` protocol (such as certain revisions of the Inphic IN9 and Delux M800 Pro), this tool may also work with them out of the box.

## License

[MIT](LICENSE)
