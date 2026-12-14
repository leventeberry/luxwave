"""Lian Li Uni Hub SL-Infinity (USB 0cf2:a102), driven directly over HID.

From L-Connect captures (docs/sl-infinity.md):
- Commands: 7-byte FEATURE reports `e0 ...`. Colors: 353-byte OUTPUT report `e0 3C <R B G ...>`.
- 4 ports x 2 channels: channel 2p = inner ring (8 LEDs/fan), 2p+1 = outer ring (12 LEDs/fan).
- Commit per channel: `e0 1C <mode> <speed> <direction> <brightness>`.
"""
import threading
import time

from ._hid import hid

from .base import Device, Setting, State, cap460

VID, PID = 0x0CF2, 0xA102
INNER_LEDS, OUTER_LEDS = 8, 12

HW_MODE = {"static": 0x01, "breathing": 0x02, "spectrum": 0x04, "rainbow": 0x05, "staggered": 0x18,
           "tide": 0x1A, "runway": 0x1C, "mixing": 0x1E, "stack": 0x20, "neon": 0x22,
           "meteor": 0x24, "tunnel": 0x29, "off": 0x01}
SPEEDS = [0x02, 0x01, 0x00, 0xFF, 0xFE]            # slowest .. fastest


def _brightness(pct):
    for limit, code in ((88, 0x00), (63, 0x01), (38, 0x02), (5, 0x03)):
        if pct >= limit:
            return code
    return 0x08


class SLInfinity(Device):
    driver = "slinf"
    usb_id = (VID, PID)
    name = "Fan hub"
    vendor = "Lian Li Uni Hub SL-Infinity"
    icon = "weather-windy-symbolic"
    status = "verified"
    effects = ["rainbow", "static", "breathing", "spectrum", "meteor", "runway", "tide", "mixing",
               "stack", "neon", "tunnel", "staggered", "off"]
    max_colors = 4
    openrgb_detectors = ["Lian Li Uni Hub - SL Infinity"]
    cooling = {str(p): (f"Port {p} fans", "fan", f"fan{p}.rpm") for p in range(1, 5)}
    settings = [Setting(f"fans_port{p}", f"Fans on port {p}", "int", 4, 0, 6,
                        "How many fans are chained on this hub port") for p in range(1, 5)]

    def describe(self):
        n = sum(int(self.options[f"fans_port{p}"]) for p in range(1, 5))
        return f"{n} fan slots on 4 ports"

    def __init__(self, usb=None, board=None):
        super().__init__(usb, board)
        self.lock = threading.Lock()          # lighting and fan control never talk to the hub at once

    def _open(self):
        for d in hid.enumerate(VID, PID):
            if d.get("usage_page") == 0xFF72 or d.get("interface_number") == 1:
                dev = hid.device()
                dev.open_path(d["path"])
                return dev
        raise RuntimeError("hub not found")

    def _cmd(self, dev, *b):
        dev.send_feature_report(bytes([0xE0, *b]).ljust(7, b"\0"))
        time.sleep(0.02)

    def read_cooling(self):
        """Fan RPM per port: send `e0 50 00`, then fetch input report 0xE0 (u16 BE per port)."""
        with self.lock:
            dev = self._open()
            try:
                self._cmd(dev, 0x50, 0x00)
                r = bytes(dev.get_input_report(0xE0, 65))
            finally:
                dev.close()
        return {f"fan{p}.rpm": int.from_bytes(r[2 * p - 1:2 * p + 1], "big") for p in range(1, 5)}

    def set_cooling(self, channel, duty):
        """`e0 10 62 XY`: X = the port's bit in the high nibble, Y = the same bit in the low nibble for
        motherboard sync (L-Connect: 11 22 44 88 = sync on, 10 20 40 80 = off). Then `e0 2P 00 DD` (duty)."""
        port = int(channel)
        bit = 1 << (port - 1)                 # ports 1-4 -> 1, 2, 4, 8
        with self.lock:
            dev = self._open()
            try:
                if duty is None:
                    self._cmd(dev, 0x10, 0x62, bit << 4 | bit)
                else:
                    self._cmd(dev, 0x10, 0x62, bit << 4)
                    self._cmd(dev, 0x20 + port - 1, 0x00, max(0, min(100, int(duty))))
            finally:
                dev.close()

    def apply(self, state: State):
        with self.lock:
            self._apply(state)

    def _apply(self, state: State):
        effect = self.pick_effect(state.effect)
        colors = [(0, 0, 0)] if effect == "off" else [cap460(c) for c in state.led_rgb()]
        fans = [int(self.options[f"fans_port{p}"]) for p in range(1, 5)]
        dev = self._open()

        def cmd(*b):
            dev.send_feature_report(bytes([0xE0, *b]).ljust(7, b"\0"))
            time.sleep(0.03)

        try:
            cmd(0x50, 0x01)
            for port in range(4):
                cmd(0x10, 0x60, port + 1, max(fans[port], 1))
            for ch in range(7, -1, -1):
                per_fan = OUTER_LEDS if ch % 2 else INNER_LEDS
                n = max(fans[ch // 2], 1) * per_fan
                data = bytearray([0xE0, 0x30 + ch])
                for i in range(min(n, 117)):
                    r, g, b = colors[(i // per_fan) % len(colors)]
                    data += bytes((r, b, g))
                dev.write(bytes(data.ljust(353, b"\0")))
                time.sleep(0.03)
                cmd(0x10 + ch, HW_MODE[effect], SPEEDS[max(0, min(4, state.speed))], 0x00,
                    0x08 if effect == "off" else _brightness(state.brightness))
            cmd(0x60, 0x00, 0x01)
        finally:
            dev.close()
