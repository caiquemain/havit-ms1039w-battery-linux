#!/usr/bin/env python3
"""System tray battery monitor for the Havit MS1039W mouse on Linux.

Registers an org.kde.StatusNotifierItem + com.canonical.dbusmenu service over Gio
D-Bus (no external pip or extra system packages required) so it integrates natively
with Ubuntu AppIndicators (GNOME), KDE Plasma, XFCE, Waybar, and other SNI trays.
"""

from __future__ import annotations

import locale
import os
import signal
import subprocess
import sys
import time
from typing import Optional

import gi

gi.require_version("Gio", "2.0")
gi.require_version("GLib", "2.0")
from gi.repository import Gio, GLib

from havit_battery import BatteryStatus, ChargingEstimator, HavitMouseReader, format_eta

APP_ID = "havit-ms1039w-battery"
BUS_NAME = f"org.kde.StatusNotifierItem-{os.getpid()}-1"
SNI_PATH = "/StatusNotifierItem"
MENU_PATH = "/MenuBar"

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ICON_DIR = os.path.join(BASE_DIR, "icons")

POLL_INTERVAL_SECONDS = 30
LOW_BATTERY_THRESHOLD = 20
CRITICAL_BATTERY_THRESHOLD = 10

STRINGS = {
    "en": {
        "reading": "Havit MS1039W: Reading...",
        "checking": "Connection: checking...",
        "disconnected": "Havit MS1039W: Disconnected",
        "no_receiver": "Receiver not detected",
        "last_reading": "Last reading: {pct}% at {ts}",
        "charging": "Charging",
        "charging_eta": "Charging • {eta} left",
        "fully_charged": "Fully charged",
        "in_use": "In use",
        "status_active": "Havit MS1039W: {pct}% ({state})",
        "detail_active": "Connection: {mode}  •  Updated at {ts}",
        "status_sleep_pct": "Havit MS1039W: {pct}% (Sleeping)",
        "detail_sleep_pct": "Connection: {mode}  •  Last reading at {ts}",
        "status_sleep": "Havit MS1039W: Sleeping",
        "detail_sleep": "Connection: {mode}  •  Move mouse to update",
        "refresh": "Refresh now",
        "test_notif": "Test low-battery notification",
        "quit": "Quit",
        "notif_charging_title": "Mouse charging",
        "notif_charging_body": "Havit MS1039W plugged in ({pct}%). Estimated time: {eta}.",
        "notif_critical_title": "Mouse battery critical ({pct}%)",
        "notif_critical_body": "Havit MS1039W is almost out of battery. Plug in the USB-C cable now!",
        "notif_low_title": "Mouse battery low ({pct}%)",
        "notif_low_body": "Havit MS1039W is running low. Plug in the USB-C cable soon.",
        "notif_test_body": "Test alert: plug the USB-C cable into your Havit MS1039W.",
    },
    "pt": {
        "reading": "Havit MS1039W: Lendo...",
        "checking": "Conexão: verificando...",
        "disconnected": "Havit MS1039W: Desconectado",
        "no_receiver": "Receptor não detectado",
        "last_reading": "Última leitura: {pct}% às {ts}",
        "charging": "Carregando",
        "charging_eta": "Carregando • {eta} restantes",
        "fully_charged": "Carga completa",
        "in_use": "Em uso",
        "status_active": "Havit MS1039W: {pct}% ({state})",
        "detail_active": "Conexão: {mode}  •  Atualizado às {ts}",
        "status_sleep_pct": "Havit MS1039W: {pct}% (Em repouso)",
        "detail_sleep_pct": "Conexão: {mode}  •  Última leitura às {ts}",
        "status_sleep": "Havit MS1039W: Em repouso",
        "detail_sleep": "Conexão: {mode}  •  Mova o mouse para atualizar",
        "refresh": "Atualizar agora",
        "test_notif": "Testar notificação de bateria baixa",
        "quit": "Sair",
        "notif_charging_title": "Mouse carregando",
        "notif_charging_body": "Havit MS1039W conectado ({pct}%). Tempo estimado: {eta}.",
        "notif_critical_title": "Bateria do mouse crítica ({pct}%)",
        "notif_critical_body": "O Havit MS1039W está quase descarregando. Conecte o cabo USB-C agora!",
        "notif_low_title": "Bateria do mouse baixa ({pct}%)",
        "notif_low_body": "O Havit MS1039W está perto de descarregar. Conecte o cabo USB-C em breve.",
        "notif_test_body": "Teste de alerta: conecte o cabo USB-C no seu Havit MS1039W.",
    },
}


def detect_lang() -> str:
    for var in ("LC_ALL", "LC_MESSAGES", "LANGUAGE", "LANG"):
        val = os.environ.get(var, "")
        if val:
            return "pt" if val.lower().startswith("pt") else "en"
    loc = locale.getlocale()[0] or ""
    return "pt" if loc.lower().startswith("pt") else "en"


LANG = detect_lang()
T = STRINGS[LANG]

SNI_XML = """
<node>
  <interface name="org.kde.StatusNotifierItem">
    <property name="Category" type="s" access="read"/>
    <property name="Id" type="s" access="read"/>
    <property name="Title" type="s" access="read"/>
    <property name="Status" type="s" access="read"/>
    <property name="WindowId" type="i" access="read"/>
    <property name="IconThemePath" type="s" access="read"/>
    <property name="IconName" type="s" access="read"/>
    <property name="IconPixmap" type="a(iiay)" access="read"/>
    <property name="AttentionIconName" type="s" access="read"/>
    <property name="AttentionIconPixmap" type="a(iiay)" access="read"/>
    <property name="AttentionMovieName" type="s" access="read"/>
    <property name="OverlayIconName" type="s" access="read"/>
    <property name="OverlayIconPixmap" type="a(iiay)" access="read"/>
    <property name="Menu" type="o" access="read"/>
    <property name="ItemIsMenu" type="b" access="read"/>
    <property name="XAyatanaLabel" type="s" access="read"/>
    <property name="XAyatanaLabelGuide" type="s" access="read"/>
    <method name="ContextMenu">
      <arg name="x" type="i" direction="in"/>
      <arg name="y" type="i" direction="in"/>
    </method>
    <method name="Activate">
      <arg name="x" type="i" direction="in"/>
      <arg name="y" type="i" direction="in"/>
    </method>
    <method name="SecondaryActivate">
      <arg name="x" type="i" direction="in"/>
      <arg name="y" type="i" direction="in"/>
    </method>
    <method name="Scroll">
      <arg name="delta" type="i" direction="in"/>
      <arg name="orientation" type="s" direction="in"/>
    </method>
    <signal name="NewTitle"/>
    <signal name="NewIcon"/>
    <signal name="NewAttentionIcon"/>
    <signal name="NewOverlayIcon"/>
    <signal name="NewStatus">
      <arg name="status" type="s"/>
    </signal>
    <signal name="XAyatanaNewLabel">
      <arg name="label" type="s"/>
      <arg name="guide" type="s"/>
    </signal>
  </interface>
</node>
"""

DBUSMENU_XML = """
<node>
  <interface name="com.canonical.dbusmenu">
    <property name="Version" type="u" access="read"/>
    <property name="TextDirection" type="s" access="read"/>
    <property name="Status" type="s" access="read"/>
    <property name="IconThemePath" type="as" access="read"/>
    <method name="GetLayout">
      <arg name="parentId" type="i" direction="in"/>
      <arg name="recursionDepth" type="i" direction="in"/>
      <arg name="propertyNames" type="as" direction="in"/>
      <arg name="revision" type="u" direction="out"/>
      <arg name="layout" type="(ia{sv}av)" direction="out"/>
    </method>
    <method name="GetGroupProperties">
      <arg name="ids" type="ai" direction="in"/>
      <arg name="propertyNames" type="as" direction="in"/>
      <arg name="properties" type="a(ia{sv})" direction="out"/>
    </method>
    <method name="GetProperty">
      <arg name="id" type="i" direction="in"/>
      <arg name="name" type="s" direction="in"/>
      <arg name="value" type="v" direction="out"/>
    </method>
    <method name="Event">
      <arg name="id" type="i" direction="in"/>
      <arg name="eventId" type="s" direction="in"/>
      <arg name="data" type="v" direction="in"/>
      <arg name="timestamp" type="u" direction="in"/>
    </method>
    <method name="EventGroup">
      <arg name="events" type="a(isvu)" direction="in"/>
      <arg name="idErrors" type="ai" direction="out"/>
    </method>
    <method name="AboutToShow">
      <arg name="id" type="i" direction="in"/>
      <arg name="needUpdate" type="b" direction="out"/>
    </method>
    <method name="AboutToShowGroup">
      <arg name="ids" type="ai" direction="in"/>
      <arg name="updatesNeeded" type="ai" direction="out"/>
      <arg name="idErrors" type="ai" direction="out"/>
    </method>
    <signal name="LayoutUpdated">
      <arg name="revision" type="u"/>
      <arg name="parent" type="i"/>
    </signal>
  </interface>
</node>
"""


def send_notification(title: str, body: str, icon_name: str, urgency: str = "normal") -> None:
    icon_path = os.path.join(ICON_DIR, f"{icon_name}.svg")
    icon_arg = icon_path if os.path.exists(icon_path) else "input-mouse"
    try:
        subprocess.Popen(
            [
                "notify-send",
                "-a",
                "Havit MS1039W",
                "-u",
                urgency,
                "-i",
                icon_arg,
                title,
                body,
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except OSError:
        pass


def choose_icon(pct: Optional[int], charging: bool, connected: bool) -> str:
    if not connected:
        return "mouse-battery-offline"
    if charging:
        return "mouse-battery-charging"
    if pct is None:
        return "mouse-battery-offline"
    if pct >= 85:
        return "mouse-battery-full"
    if pct >= 55:
        return "mouse-battery-good"
    if pct >= 30:
        return "mouse-battery-medium"
    if pct > CRITICAL_BATTERY_THRESHOLD:
        return "mouse-battery-low"
    return "mouse-battery-critical"


class MouseBatteryTray:
    def __init__(self, loop: GLib.MainLoop) -> None:
        self.loop = loop
        self.reader = HavitMouseReader()
        self.eta = ChargingEstimator()
        self.connection: Optional[Gio.DBusConnection] = None

        self.icon_name = "mouse-battery-offline"
        self.label = ""
        self.status_line = T["reading"]
        self.detail_line = T["checking"]
        self.menu_revision = 1

        self.last_known_pct: Optional[int] = None
        self.last_known_time: str = ""
        self.notified_low = False
        self.notified_critical = False
        self.was_charging = False

        self._sni_info = Gio.DBusNodeInfo.new_for_xml(SNI_XML)
        self._menu_info = Gio.DBusNodeInfo.new_for_xml(DBUSMENU_XML)

    def start(self) -> None:
        self.connection = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        self.connection.register_object(
            SNI_PATH,
            self._sni_info.interfaces[0],
            self._on_sni_method,
            self._on_sni_get_prop,
            None,
        )
        self.connection.register_object(
            MENU_PATH,
            self._menu_info.interfaces[0],
            self._on_menu_method,
            self._on_menu_get_prop,
            None,
        )

        Gio.bus_own_name_on_connection(
            self.connection,
            BUS_NAME,
            Gio.BusNameOwnerFlags.NONE,
            self._on_name_acquired,
            None,
        )

        self.connection.signal_subscribe(
            "org.freedesktop.DBus",
            "org.freedesktop.DBus",
            "NameOwnerChanged",
            "/org/freedesktop/DBus",
            "org.kde.StatusNotifierWatcher",
            Gio.DBusSignalFlags.NONE,
            self._on_watcher_owner_changed,
        )

        self.poll_battery()
        GLib.timeout_add_seconds(POLL_INTERVAL_SECONDS, self._on_timer)

    def _on_name_acquired(self, _conn: Gio.DBusConnection, _name: str) -> None:
        self._register_with_watcher()

    def _on_watcher_owner_changed(
        self,
        _conn: Gio.DBusConnection,
        _sender: str,
        _path: str,
        _iface: str,
        _signal: str,
        params: GLib.Variant,
    ) -> None:
        _name, _old_owner, new_owner = params.unpack()
        if new_owner:
            GLib.timeout_add_seconds(1, self._register_with_watcher_once)

    def _register_with_watcher_once(self) -> bool:
        self._register_with_watcher()
        return False

    def _register_with_watcher(self) -> None:
        if self.connection is None:
            return
        try:
            self.connection.call_sync(
                "org.kde.StatusNotifierWatcher",
                "/StatusNotifierWatcher",
                "org.kde.StatusNotifierWatcher",
                "RegisterStatusNotifierItem",
                GLib.Variant("(s)", (BUS_NAME,)),
                None,
                Gio.DBusCallFlags.NONE,
                2000,
                None,
            )
        except GLib.Error:
            pass

    def _on_timer(self) -> bool:
        self.poll_battery()
        return True

    def poll_battery(self) -> None:
        st: BatteryStatus = self.reader.read()
        now_str = time.strftime("%H:%M")

        if not st.connected:
            self.eta.reset()
            self.icon_name = choose_icon(None, False, False)
            self.label = ""
            self.status_line = T["disconnected"]
            self.detail_line = (
                T["last_reading"].format(pct=self.last_known_pct, ts=self.last_known_time)
                if self.last_known_pct is not None
                else T["no_receiver"]
            )
        elif st.awake and st.percentage is not None:
            pct = st.percentage
            charging = st.charging
            eta_min = self.eta.update(pct, charging)
            eta_txt = format_eta(eta_min, LANG)
            self.last_known_pct = pct
            self.last_known_time = now_str
            self.icon_name = choose_icon(pct, charging, True)
            self.label = f"⚡ {pct}%" if charging else f"{pct}%"
            if charging:
                state_txt = T["fully_charged"] if eta_min == 0 else T["charging_eta"].format(eta=eta_txt)
            else:
                state_txt = T["in_use"]
            self.status_line = T["status_active"].format(pct=pct, state=state_txt)
            self.detail_line = T["detail_active"].format(mode=st.mode, ts=now_str)
            self._handle_notifications(pct, charging, eta_txt)
        else:
            pct = self.last_known_pct
            charging = st.charging
            eta_min = self.eta.update(pct, charging)
            eta_txt = format_eta(eta_min, LANG)
            if charging:
                self.icon_name = "mouse-battery-charging"
                self.label = f"⚡ {pct}%" if pct is not None else "⚡"
                if pct is not None:
                    state_txt = T["fully_charged"] if eta_min == 0 else T["charging_eta"].format(eta=eta_txt)
                    self.status_line = T["status_active"].format(pct=pct, state=state_txt)
                    self._handle_notifications(pct, True, eta_txt)
                else:
                    self.status_line = f"Havit MS1039W: {T['charging']}"
                self.detail_line = T["detail_active"].format(mode=st.mode, ts=now_str)
            elif pct is not None:
                self.icon_name = choose_icon(pct, False, True)
                self.label = f"{pct}%"
                self.status_line = T["status_sleep_pct"].format(pct=pct)
                self.detail_line = T["detail_sleep_pct"].format(
                    mode=st.mode, ts=self.last_known_time
                )
            else:
                self.icon_name = "mouse-battery-offline"
                self.label = ""
                self.status_line = T["status_sleep"]
                self.detail_line = T["detail_sleep"].format(mode=st.mode)

        self.menu_revision += 1
        self._emit_updates()

    def _handle_notifications(self, pct: int, charging: bool, eta_txt: str = "") -> None:
        if charging:
            self.notified_low = False
            self.notified_critical = False
            if not self.was_charging:
                send_notification(
                    T["notif_charging_title"],
                    T["notif_charging_body"].format(pct=pct, eta=eta_txt or "—"),
                    "mouse-battery-charging",
                    urgency="low",
                )
            self.was_charging = True
            return

        self.was_charging = False

        if pct > LOW_BATTERY_THRESHOLD + 5:
            self.notified_low = False
            self.notified_critical = False
            return

        if pct <= CRITICAL_BATTERY_THRESHOLD and not self.notified_critical:
            self.notified_critical = True
            self.notified_low = True
            send_notification(
                T["notif_critical_title"].format(pct=pct),
                T["notif_critical_body"],
                "mouse-battery-critical",
                urgency="critical",
            )
        elif pct <= LOW_BATTERY_THRESHOLD and not self.notified_low:
            self.notified_low = True
            send_notification(
                T["notif_low_title"].format(pct=pct),
                T["notif_low_body"],
                "mouse-battery-low",
                urgency="normal",
            )

    def _emit_updates(self) -> None:
        if self.connection is None:
            return
        try:
            self.connection.emit_signal(
                None, SNI_PATH, "org.kde.StatusNotifierItem", "NewIcon", None
            )
            self.connection.emit_signal(
                None,
                SNI_PATH,
                "org.kde.StatusNotifierItem",
                "XAyatanaNewLabel",
                GLib.Variant("(ss)", (self.label, "⚡ 100%")),
            )
            self.connection.emit_signal(
                None,
                SNI_PATH,
                "org.freedesktop.DBus.Properties",
                "PropertiesChanged",
                GLib.Variant(
                    "(sa{sv}as)",
                    (
                        "org.kde.StatusNotifierItem",
                        {
                            "IconName": GLib.Variant("s", self.icon_name),
                            "XAyatanaLabel": GLib.Variant("s", self.label),
                        },
                        [],
                    ),
                ),
            )
            self.connection.emit_signal(
                None,
                MENU_PATH,
                "com.canonical.dbusmenu",
                "LayoutUpdated",
                GLib.Variant("(ui)", (self.menu_revision, 0)),
            )
        except GLib.Error:
            pass

    def _on_sni_get_prop(
        self,
        _conn: Gio.DBusConnection,
        _sender: str,
        _path: str,
        _iface: str,
        prop: str,
    ) -> Optional[GLib.Variant]:
        props = {
            "Category": GLib.Variant("s", "Hardware"),
            "Id": GLib.Variant("s", APP_ID),
            "Title": GLib.Variant("s", "Havit MS1039W"),
            "Status": GLib.Variant("s", "Active"),
            "WindowId": GLib.Variant("i", 0),
            "IconThemePath": GLib.Variant("s", ICON_DIR),
            "IconName": GLib.Variant("s", self.icon_name),
            "IconPixmap": GLib.Variant("a(iiay)", []),
            "AttentionIconName": GLib.Variant("s", "mouse-battery-critical"),
            "AttentionIconPixmap": GLib.Variant("a(iiay)", []),
            "AttentionMovieName": GLib.Variant("s", ""),
            "OverlayIconName": GLib.Variant("s", ""),
            "OverlayIconPixmap": GLib.Variant("a(iiay)", []),
            "Menu": GLib.Variant("o", MENU_PATH),
            "ItemIsMenu": GLib.Variant("b", True),
            "XAyatanaLabel": GLib.Variant("s", self.label),
            "XAyatanaLabelGuide": GLib.Variant("s", "⚡ 100%"),
        }
        return props.get(prop)

    def _on_sni_method(
        self,
        _conn: Gio.DBusConnection,
        _sender: str,
        _path: str,
        _iface: str,
        method: str,
        _params: GLib.Variant,
        invocation: Gio.DBusMethodInvocation,
    ) -> None:
        if method in ("Activate", "SecondaryActivate"):
            self.poll_battery()
        invocation.return_value(None)

    def _menu_items(self) -> list[tuple[int, dict[str, GLib.Variant]]]:
        return [
            (
                1,
                {
                    "label": GLib.Variant("s", self.status_line),
                    "enabled": GLib.Variant("b", False),
                },
            ),
            (
                2,
                {
                    "label": GLib.Variant("s", self.detail_line),
                    "enabled": GLib.Variant("b", False),
                },
            ),
            (3, {"type": GLib.Variant("s", "separator")}),
            (
                4,
                {
                    "label": GLib.Variant("s", T["refresh"]),
                    "enabled": GLib.Variant("b", True),
                },
            ),
            (
                5,
                {
                    "label": GLib.Variant("s", T["test_notif"]),
                    "enabled": GLib.Variant("b", True),
                },
            ),
            (6, {"type": GLib.Variant("s", "separator")}),
            (
                7,
                {
                    "label": GLib.Variant("s", T["quit"]),
                    "enabled": GLib.Variant("b", True),
                },
            ),
        ]

    def _build_layout_variant(self) -> GLib.Variant:
        children = [
            GLib.Variant("(ia{sv}av)", (item_id, props, []))
            for item_id, props in self._menu_items()
        ]
        root_props = {"children-display": GLib.Variant("s", "submenu")}
        return GLib.Variant("(u(ia{sv}av))", (self.menu_revision, (0, root_props, children)))

    def _on_menu_get_prop(
        self,
        _conn: Gio.DBusConnection,
        _sender: str,
        _path: str,
        _iface: str,
        prop: str,
    ) -> Optional[GLib.Variant]:
        props = {
            "Version": GLib.Variant("u", 3),
            "TextDirection": GLib.Variant("s", "ltr"),
            "Status": GLib.Variant("s", "normal"),
            "IconThemePath": GLib.Variant("as", [ICON_DIR]),
        }
        return props.get(prop)

    def _on_menu_method(
        self,
        _conn: Gio.DBusConnection,
        _sender: str,
        _path: str,
        _iface: str,
        method: str,
        params: GLib.Variant,
        invocation: Gio.DBusMethodInvocation,
    ) -> None:
        if method == "GetLayout":
            invocation.return_value(self._build_layout_variant())
        elif method == "GetGroupProperties":
            ids = set(params.unpack()[0])
            res = [(i, p) for i, p in self._menu_items() if i in ids]
            invocation.return_value(GLib.Variant("(a(ia{sv}))", (res,)))
        elif method == "GetProperty":
            item_id, prop_name = params.unpack()
            for i, p in self._menu_items():
                if i == item_id and prop_name in p:
                    invocation.return_value(GLib.Variant("(v)", (p[prop_name],)))
                    return
            invocation.return_value(GLib.Variant("(v)", (GLib.Variant("s", ""),)))
        elif method == "AboutToShow":
            self.poll_battery()
            invocation.return_value(GLib.Variant("(b)", (True,)))
        elif method == "AboutToShowGroup":
            self.poll_battery()
            invocation.return_value(GLib.Variant("(aiai)", ([0], [])))
        elif method == "Event":
            item_id, event_id, _data, _ts = params.unpack()
            if event_id == "clicked":
                self._handle_menu_click(item_id)
            invocation.return_value(None)
        elif method == "EventGroup":
            for item_id, event_id, _data, _ts in params.unpack()[0]:
                if event_id == "clicked":
                    self._handle_menu_click(item_id)
            invocation.return_value(GLib.Variant("(ai)", ([],)))
        else:
            invocation.return_value(None)

    def _handle_menu_click(self, item_id: int) -> None:
        if item_id == 4:
            self.poll_battery()
        elif item_id == 5:
            pct = self.last_known_pct if self.last_known_pct is not None else 15
            send_notification(
                T["notif_low_title"].format(pct=pct),
                T["notif_test_body"],
                "mouse-battery-low",
                urgency="normal",
            )
        elif item_id == 7:
            self.loop.quit()


def main() -> int:
    loop = GLib.MainLoop()
    tray = MouseBatteryTray(loop)

    def _quit(*_args) -> None:
        loop.quit()

    signal.signal(signal.SIGINT, _quit)
    signal.signal(signal.SIGTERM, _quit)

    tray.start()
    loop.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
