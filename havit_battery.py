#!/usr/bin/env python3
"""HID battery reader for the Havit MS1039W wireless gaming mouse (Telink 248A:5B2F / 248A:5B2E)."""

from __future__ import annotations

import argparse
import dataclasses
import fcntl
import glob
import json
import os
import sys
import time
from typing import Optional

VENDOR_ID = "0000248A"
WIRELESS_PIDS = {"00005B2F"}
WIRED_PIDS = {"00005B2E"}
ALL_PIDS = WIRELESS_PIDS | WIRED_PIDS

REPORT_ID = 0x0C
REPORT_SIZE = 33  # 1 byte Report ID + 32 bytes payload
# Havit MS1039W 500 mAh battery: ~90 min full charge (~0.9 min per 1%)
DEFAULT_CHARGE_MIN_PER_PCT = 0.9


def format_eta(minutes: Optional[int], lang: str = "en") -> str:
    if minutes is None:
        return ""
    if minutes <= 0:
        return "Carga completa" if lang == "pt" else "Fully charged"
    if minutes < 60:
        return f"~{minutes} min"
    hours, rem = divmod(minutes, 60)
    if rem == 0:
        return f"~{hours}h"
    return f"~{hours}h {rem:02d}min"


class ChargingEstimator:
    """Estimates remaining charge time using measured charge rate with a hardware baseline."""

    def __init__(self, default_min_per_pct: float = DEFAULT_CHARGE_MIN_PER_PCT) -> None:
        self.default_min_per_pct = default_min_per_pct
        self._start_time: Optional[float] = None
        self._start_pct: Optional[int] = None

    def reset(self) -> None:
        self._start_time = None
        self._start_pct = None

    def update(self, pct: Optional[int], charging: bool) -> Optional[int]:
        if not charging or pct is None:
            self.reset()
            return None
        if pct >= 100:
            return 0

        now = time.monotonic()
        if self._start_time is None or self._start_pct is None or pct < self._start_pct:
            self._start_time = now
            self._start_pct = pct

        elapsed_min = (now - self._start_time) / 60.0
        delta_pct = pct - self._start_pct
        rate = self.default_min_per_pct

        if delta_pct >= 2 and elapsed_min >= 2.0:
            measured = elapsed_min / delta_pct
            measured = max(self.default_min_per_pct * 0.3, min(self.default_min_per_pct * 3.5, measured))
            weight = min(1.0, delta_pct / 5.0)
            rate = (1.0 - weight) * self.default_min_per_pct + weight * measured

        remaining = max(1, round((100 - pct) * rate))
        return remaining


def _hidiocsfeature(size: int) -> int:
    return (3 << 30) | (size << 16) | (ord("H") << 8) | 0x06


def _hidiocgfeature(size: int) -> int:
    return (3 << 30) | (size << 16) | (ord("H") << 8) | 0x07


@dataclasses.dataclass
class BatteryStatus:
    connected: bool
    awake: bool
    percentage: Optional[int]
    charging: bool
    mode: str  # "2.4GHz", "USB-C", or "Disconnected"
    model: str = "Havit MS1039W"
    firmware_tag: str = ""
    raw_hex: str = ""
    device_path: str = ""
    wired_detected: bool = False
    permission_denied: bool = False


def _descriptor_has_feature_0c(sysfs_hidraw_dir: str) -> bool:
    desc_path = os.path.join(sysfs_hidraw_dir, "device", "report_descriptor")
    try:
        with open(desc_path, "rb") as f:
            desc = f.read()
        # Vendor Usage Page 0xFF00 (06 00 ff) + Report ID 0x0C (85 0c)
        return b"\x06\x00\xff" in desc and b"\x85\x0c" in desc
    except OSError:
        return False


def find_mouse_hidraw() -> list[tuple[str, str]]:
    """Return list of (dev_path, mode) tuples matching the mouse control interface.
    Wired interfaces (USB-C) are listed first so they take priority when connected.
    """
    wired: list[tuple[str, str]] = []
    wireless: list[tuple[str, str]] = []

    for sysfs_dir in sorted(glob.glob("/sys/class/hidraw/hidraw*")):
        uevent_path = os.path.join(sysfs_dir, "device", "uevent")
        try:
            with open(uevent_path, "r", encoding="utf-8", errors="ignore") as f:
                content = f.read()
        except OSError:
            continue

        hid_id = ""
        for line in content.splitlines():
            if line.startswith("HID_ID="):
                hid_id = line.split("=", 1)[1].strip().upper()
                break

        parts = hid_id.split(":")
        if len(parts) != 3:
            continue
        _, vid, pid = parts
        if vid != VENDOR_ID or pid not in ALL_PIDS:
            continue

        if not _descriptor_has_feature_0c(sysfs_dir):
            continue

        dev_name = os.path.basename(sysfs_dir)
        dev_path = f"/dev/{dev_name}"
        if pid in WIRED_PIDS:
            wired.append((dev_path, "USB-C"))
        else:
            wireless.append((dev_path, "2.4GHz"))

    return wired + wireless


class HavitMouseReader:
    def __init__(self) -> None:
        self._seq = 1

    def _next_seq(self) -> int:
        val = self._seq
        self._seq = (self._seq % 250) + 1
        return val

    def _query_device(
        self, dev_path: str, mode: str, wired_detected: bool
    ) -> tuple[Optional[BatteryStatus], bool]:
        """Returns (BatteryStatus | None, permission_denied)."""
        try:
            fd = os.open(dev_path, os.O_RDWR)
        except PermissionError:
            return None, True
        except OSError:
            return None, False

        try:
            seq_hs = self._next_seq()
            hs = bytearray(REPORT_SIZE)
            hs[0:8] = bytes([REPORT_ID, 0x01, 0xF0, 0x00, seq_hs, 0x01, 0x01, 0xFF])
            fcntl.ioctl(fd, _hidiocsfeature(REPORT_SIZE), hs)
            time.sleep(0.03)

            seq_q = self._next_seq()
            q = bytearray(REPORT_SIZE)
            q[0:7] = bytes([REPORT_ID, 0x01, 0x20, 0x00, seq_q, 0x00, 0x00])
            fcntl.ioctl(fd, _hidiocsfeature(REPORT_SIZE), q)
            time.sleep(0.04)

            resp = bytearray(REPORT_SIZE)
            resp[0] = REPORT_ID
            fcntl.ioctl(fd, _hidiocgfeature(REPORT_SIZE), resp)

            raw_hex = resp.hex(" ")
            effective_mode = "USB-C" if (mode == "USB-C" or wired_detected) else mode

            if resp[0] != REPORT_ID or resp[1] != 0x01 or resp[2] != 0x20:
                return (
                    BatteryStatus(
                        connected=True,
                        awake=False,
                        percentage=None,
                        charging=wired_detected,
                        mode=effective_mode,
                        raw_hex=raw_hex,
                        device_path=dev_path,
                        wired_detected=wired_detected,
                    ),
                    False,
                )

            ok_flag = resp[5]
            pct = resp[18]  # byte 0x12
            charge_byte = resp[19]  # byte 0x13

            fw_bytes = bytes(b for b in resp[8:13] if 32 <= b <= 126)
            fw_tag = fw_bytes.decode("ascii", errors="ignore")

            if ok_flag != 0x01 or pct == 0 or pct > 100:
                return (
                    BatteryStatus(
                        connected=True,
                        awake=False,
                        percentage=None,
                        charging=wired_detected or (charge_byte in (1, 2)),
                        mode=effective_mode,
                        firmware_tag=fw_tag,
                        raw_hex=raw_hex,
                        device_path=dev_path,
                        wired_detected=wired_detected,
                    ),
                    False,
                )

            charging = (charge_byte != 0) or (wired_detected and pct < 100)

            return (
                BatteryStatus(
                    connected=True,
                    awake=True,
                    percentage=pct,
                    charging=charging,
                    mode=effective_mode,
                    firmware_tag=fw_tag,
                    raw_hex=raw_hex,
                    device_path=dev_path,
                    wired_detected=wired_detected,
                ),
                False,
            )
        except OSError:
            return None, False
        finally:
            os.close(fd)

    def read(self) -> BatteryStatus:
        devices = find_mouse_hidraw()
        if not devices:
            return BatteryStatus(
                connected=False,
                awake=False,
                percentage=None,
                charging=False,
                mode="Disconnected",
            )

        wired_detected = any(mode == "USB-C" for _, mode in devices)
        last_status: Optional[BatteryStatus] = None
        any_perm_denied = False

        for dev_path, mode in devices:
            st, perm_denied = self._query_device(dev_path, mode, wired_detected)
            if perm_denied:
                any_perm_denied = True
                continue
            if st is None:
                continue
            if st.awake and st.percentage is not None:
                st.permission_denied = any_perm_denied
                return st
            last_status = st

        if last_status is not None:
            last_status.permission_denied = any_perm_denied
            return last_status

        return BatteryStatus(
            connected=wired_detected or bool(devices),
            awake=False,
            percentage=None,
            charging=wired_detected,
            mode="USB-C" if wired_detected else "2.4GHz",
            wired_detected=wired_detected,
            permission_denied=any_perm_denied,
        )


def _status_class(st: BatteryStatus) -> str:
    if not st.connected:
        return "disconnected"
    if st.charging:
        return "charging"
    if not st.awake or st.percentage is None:
        return "sleeping"
    if st.percentage >= 85:
        return "full"
    if st.percentage >= 55:
        return "good"
    if st.percentage >= 30:
        return "medium"
    if st.percentage > 10:
        return "low"
    return "critical"


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Read battery status from a Havit MS1039W wireless gaming mouse"
    )
    parser.add_argument("--debug", action="store_true", help="Print full raw HID response")
    parser.add_argument(
        "--json",
        action="store_true",
        help="Output JSON compatible with Waybar/Polybar custom modules",
    )
    args = parser.parse_args()

    reader = HavitMouseReader()
    st = reader.read()

    if args.json:
        eta_min: Optional[int] = None
        if st.charging and st.percentage is not None:
            eta_min = 0 if st.percentage >= 100 else max(1, round((100 - st.percentage) * DEFAULT_CHARGE_MIN_PER_PCT))
        eta_txt = format_eta(eta_min, "en")

        if not st.connected:
            text = "N/A"
            tooltip = f"{st.model}: Disconnected"
        elif st.awake and st.percentage is not None:
            text = f"⚡ {st.percentage}%" if st.charging else f"{st.percentage}%"
            state = f"Charging, {eta_txt} left" if (st.charging and eta_txt) else ("Charging" if st.charging else "Discharging")
            tooltip = f"{st.model}: {st.percentage}% ({state}, {st.mode})"
        else:
            text = "⚡" if st.charging else "zzZ"
            tooltip = f"{st.model}: Sleeping ({st.mode})"

        payload = {
            "text": text,
            "percentage": st.percentage,
            "charging": st.charging,
            "eta_minutes": eta_min,
            "eta_text": eta_txt,
            "connected": st.connected,
            "awake": st.awake,
            "mode": st.mode,
            "class": _status_class(st),
            "tooltip": tooltip,
        }
        print(json.dumps(payload, ensure_ascii=False))
        return 0

    if args.debug:
        print(f"Connected:         {st.connected}")
        print(f"Awake:             {st.awake}")
        print(f"Mode:              {st.mode}")
        print(f"Wired detected:    {st.wired_detected}")
        print(f"Permission denied: {st.permission_denied}")
        print(f"Device:            {st.device_path}")
        print(f"Firmware:          {st.firmware_tag}")
        print(f"Percentage:        {st.percentage}%")
        print(f"Charging:          {st.charging}")
        print(f"Raw hex:           {st.raw_hex}")
        return 0

    if not st.connected:
        print("Mouse disconnected")
        return 1
    if st.permission_denied and st.percentage is None:
        print("Permission denied on /dev/hidraw* (install udev/99-havit-ms1039w.rules)")
        return 2
    if not st.awake or st.percentage is None:
        chg = " (Charging)" if st.charging else ""
        print(f"Sleeping{chg} [{st.mode}]")
        return 0

    chg = ""
    if st.charging:
        eta_min = 0 if st.percentage >= 100 else max(1, round((100 - st.percentage) * DEFAULT_CHARGE_MIN_PER_PCT))
        eta_txt = format_eta(eta_min, "en")
        chg = f" (Charging, {eta_txt} left)" if eta_min > 0 else " (Fully charged)"
    print(f"{st.percentage}%{chg} [{st.mode}]")
    return 0


if __name__ == "__main__":
    sys.exit(main())
