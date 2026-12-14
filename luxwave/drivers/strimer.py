"""Lian Li Strimer Wireless via the SL V3 wireless TX dongle (USB 0416:8040).

Bulk OUT EP 0x01, 64-byte packets (docs/strimer-wireless.md). Every message carries the
TX dongle id and the Strimer's binding id. These come from pairing and are not readable
from USB yet, so they are per-user settings (from L-Connect: "Binding Controller ID").
"""
import time

import usb.core
import usb.util

from .base import Device, Setting, State, cap460, scale

VID, PID = 0x0416, 0x8040
EP_OUT = 0x01
CHUNK0 = bytes.fromhex("00000013000108840000000000" + "8c")
STATIC_TMPL = "7e000000f7{rgb}ffffffa103afbaff307e"


def _packet(n, body=b""):
    p = bytes([0x10, n, 0x08, 0x01]) + body
    return p + bytes(64 - len(p))


class StrimerWireless(Device):
    driver = "strimer"
    icon = "network-wireless-symbolic"
    status = "verified"
    effects = ["static", "off"]
    max_colors = 1
    planned = ["breathing", "rainbow", "spectrum"]
    settings = [
        Setting("tx_id", "Transmitter ID", "text", "",
                help="16 hex digits. From an L-Connect capture until auto-pairing is decoded."),
        Setting("rx_id", "Strimer binding ID", "text", "",
                help="12 hex digits: L-Connect's \"Binding Controller ID\"."),
    ]

    @classmethod
    def match(cls, usb, board):
        return usb.vid == VID and usb.pid == PID

    @property
    def name(self):
        return "Strimer cables"

    @property
    def vendor(self):
        return "Lian Li Strimer Wireless"

    def describe(self):
        return "Wireless RGB power cables" + ("" if self.ready() else " — needs pairing IDs")

    def ready(self):
        try:
            return len(bytes.fromhex(self.options["tx_id"])) == 8 and \
                len(bytes.fromhex(self.options["rx_id"])) == 6
        except ValueError:
            return False

    def apply(self, state: State):
        if not self.ready():
            raise RuntimeError("Strimer pairing IDs not set (device settings)")
        effect = self.pick_effect(state.effect)
        if effect == "off":
            r = g = b = 0
        else:
            r, g, b = cap460(scale(state.led_rgb()[0], state.brightness))
        rgb = bytes([min(r, 0xFE), min(g, 0xFE), min(b, 0xFE)]).hex()
        ids = bytes.fromhex(self.options["tx_id"]) + bytes.fromhex(self.options["rx_id"])
        msg_id = (0x05000000 + (int(time.time() * 1000) & 0x00FFFFFF)).to_bytes(4, "big")
        c0 = _packet(0, ids + msg_id + bytes([0, 2]) + CHUNK0)
        c1 = _packet(0, ids + msg_id + bytes([1, 2]) + bytes.fromhex(STATIC_TMPL.format(rgb=rgb)))
        blanks = [_packet(1), _packet(2), _packet(3)]
        cycle = [c0, *blanks, c1, *blanks]

        dev = usb.core.find(idVendor=VID, idProduct=PID)
        if dev is None:
            raise RuntimeError("Strimer transmitter not found")
        try:
            if dev.is_kernel_driver_active(0):
                dev.detach_kernel_driver(0)
            try:
                dev.get_active_configuration()
            except usb.core.USBError:
                dev.set_configuration()
            for _ in range(20):
                for p in cycle:
                    dev.write(EP_OUT, p, timeout=200)
                    time.sleep(0.00015)
                time.sleep(0.155)
        finally:
            usb.util.dispose_resources(dev)
