"""Lian Li Strimer Wireless via the SL V3 wireless TX dongle (USB 0416:8040).

Bulk OUT EP 0x01, 64-byte packets (docs/strimer-wireless.md). Every message carries the
TX dongle id and the Strimer's binding id. These come from pairing and are not readable
from USB yet, so they are per-user settings (from L-Connect: "Binding Controller ID").
"""
import base64
import functools
import json
import os
import time

import usb.core
import usb.util

from .base import Device, Setting, State, cap460, scale

VID, PID = 0x0416, 0x8040
EP_OUT = 0x01
CHUNK0 = bytes.fromhex("00000013000108840000000000" + "8c")
STATIC_TMPL = "7e000000f7{rgb}ffffffa103afbaff307e"


CHUNK = 220                                    # data bytes per chunk (4 packets)
SPEED_FACTOR = [1.75, 1.5, 1.25, 1.0, 0.75]      # speed 0..4 relative to L-Connect's default (from capture l15)
# LuxWave effect -> L-Connect effect name in strimer_effects.json
EFFECT_NAMES = {"rainbow": "RainbowWave", "meteor": "Meteor", "runway": "Runway", "tide": "Tide",
                "mixing": "Mixing", "starlight": "Twinkle", "gradient": "GradientRibbon",
                "color_transfer": "Color Transfer", "fade_out": "Fade Out", "contest": "Contest",
                "cross_over": "Cross Over", "bullet_stack": "Bullet Stack", "parallel": "Parallel",
                "shock_wave": "Shock Wave", "ripple": "Ripple", "drizzle": "Drizzling", "endless": "Endless",
                "shuttle_run": "ShuttleRun", "river": "River", "hourglass": "Hourglass", "pioneer": "Pioneer",
                "electric": "Electric Current", "transform": "Transformation", "snooker": "Snooker",
                "ping_pong": "Ping-Pong", "blow_up": "Blow Up"}


@functools.cache
def _effects():
    with open(os.path.join(os.path.dirname(__file__), "strimer_effects.json")) as f:
        return json.load(f)


def _packet(n, body=b""):
    p = bytes([0x10, n, 0x08, 0x01]) + body
    return p + bytes(64 - len(p))


class StrimerWireless(Device):
    driver = "strimer"
    usb_id = (VID, PID)
    name = "Strimer cables"
    vendor = "Lian Li Strimer Wireless"
    icon = "network-wireless-symbolic"
    status = "verified"
    effects = ["static", *EFFECT_NAMES, "off"]
    preset_colors = set(EFFECT_NAMES)       # these use L-Connect's built-in colors (previews show a palette)
    max_colors = 1
    settings = [
        Setting("tx_id", "Transmitter ID", "text", "",
                help="16 hex digits. From an L-Connect capture until auto-pairing is decoded."),
        Setting("rx_id", "Strimer binding ID", "text", "",
                help="12 hex digits: L-Connect's \"Binding Controller ID\"."),
    ]

    def describe(self):
        return "Wireless RGB power cables" + ("" if self.ready() else " — needs pairing IDs")

    def ready(self):
        try:
            return len(bytes.fromhex(self.options["tx_id"])) == 8 and \
                len(bytes.fromhex(self.options["rx_id"])) == 6
        except ValueError:
            return False

    def message(self, state: State):
        """(header, body) for this look. Static is built here; animated effects are L-Connect's own messages
        (strimer_effects.json, from capture l13) with the speed byte adjusted — their colors are L-Connect's."""
        effect = self.pick_effect(state.effect)
        if effect in ("static", "off"):
            r, g, b = (0, 0, 0) if effect == "off" else cap460(scale(state.led_rgb()[0], state.brightness))
            rgb = bytes([min(r, 0xFE), min(g, 0xFE), min(b, 0xFE)]).hex()
            return CHUNK0, bytes.fromhex(STATIC_TMPL.format(rgb=rgb))
        name = EFFECT_NAMES[effect]
        data = _effects()[name]
        header = bytearray(bytes.fromhex(data["header"]))
        # byte 13 is a frame delay (lower = faster). The captures were at L-Connect's default (speed 3 of 0-4).
        header[13] = max(1, min(255, round(header[13] * SPEED_FACTOR[max(0, min(4, state.speed))])))
        return bytes(header), base64.b64decode(data["body"])

    def apply(self, state: State):
        if not self.ready():
            raise RuntimeError("Strimer pairing IDs not set (device settings)")
        header, body = self.message(state)
        chunks = [header] + [body[i:i + CHUNK] for i in range(0, len(body), CHUNK)]
        ids = bytes.fromhex(self.options["tx_id"]) + bytes.fromhex(self.options["rx_id"])
        msg_id = (0x05000000 + (int(time.time() * 1000) & 0x00FFFFFF)).to_bytes(4, "big")
        cycle = []
        for i, c in enumerate(chunks):                  # one chunk = 4 packets: 40 + 3 x 60 data bytes
            c = c.ljust(CHUNK, b"\0")
            cycle.append(_packet(0, ids + msg_id + bytes([i, len(chunks)]) + c[:40]))
            cycle += [_packet(n, c[40 + 60 * (n - 1):40 + 60 * n]) for n in (1, 2, 3)]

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
            for _ in range(20):                         # repeat for ~3 s: it's a radio link
                for p in cycle:
                    dev.write(EP_OUT, p, timeout=200)
                    time.sleep(0.00015)
                time.sleep(0.155)
        finally:
            usb.util.dispose_resources(dev)
