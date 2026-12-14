"""Lian Li Galahad II LCD AIO (USB 0416:7395): pump-head ring LED.

HID report ID 0x01 (64 B): `01 83 <len u32 BE=19> <19-byte payload>` (docs/ga2-lcd.md, captures l11/l12/l16):
    00 FX LV SP <4 colors x RGB> DIR 00 00
FX = effect, LV = brightness step and SP = speed step (04/03/02/01/00 = 100/75/50/25/0 %),
DIR = direction. Every effect runs in the pump itself, so nothing has to keep running.
"""
import glob
import os

from .base import Device, State, cap460

VID, PID = 0x0416, 0x7395
HW_EFFECT = {"rainbow": 0x01, "spectrum": 0x02, "static": 0x03, "breathing": 0x04, "runway": 0x05, "meteor": 0x06,
             "ticker": 0x07, "fluctuation": 0x08, "transmit": 0x09, "starlight": 0x0A, "starry": 0x0B}


def _hidraw():
    for h in glob.glob("/sys/class/hidraw/hidraw*"):
        with open(f"{h}/device/uevent") as f:
            if f"{VID:08X}:{PID:08X}" in f.read().upper():
                return "/dev/" + os.path.basename(h)
    raise RuntimeError("AIO not found")


class GalahadLCD(Device):
    driver = "ga2lcd"
    usb_id = (VID, PID)
    name = "AIO pump ring"
    vendor = "Lian Li Galahad II LCD"
    description = "Ring around the pump screen"
    icon = "weather-clear-symbolic"
    status = "verified"
    effects = ["static", "breathing", "rainbow", "spectrum", "runway", "meteor", "ticker", "fluctuation",
               "transmit", "starlight", "starry", "off"]
    max_colors = 4

    def __init__(self, usb=None, board=None):
        super().__init__(usb, board)
        self._fd = None

    def _write_report(self, report):
        for attempt in (0, 1):
            try:
                if self._fd is None:
                    self._fd = os.open(_hidraw(), os.O_RDWR)
                os.write(self._fd, report)
                return
            except OSError:
                self.close()          # unplugged / re-enumerated: reopen once
                if attempt:
                    raise

    def close(self):
        if self._fd is not None:
            try:
                os.close(self._fd)
            except OSError:
                pass
            self._fd = None

    def payload(self, state: State):
        effect = self.pick_effect(state.effect)
        if effect == "off":
            fx, level, colors = HW_EFFECT["static"], 0, [(0, 0, 0)]
        else:
            fx = HW_EFFECT[effect]
            level = 0 if state.brightness <= 0 else max(1, min(4, round(state.brightness / 25)))
            colors = [cap460(c) for c in state.led_rgb()]
        speed = 0 if effect in ("static", "off") else max(0, min(4, state.speed))
        slots = [colors[i % len(colors)] for i in range(4)]
        return bytes([0x00, fx, level, speed, *[v for rgb in slots for v in rgb],
                      1 if effect == "rainbow" else 0, 0, 0])

    def apply(self, state: State):
        payload = self.payload(state)
        self._write_report((bytes([0x01, 0x83]) + len(payload).to_bytes(4, "big") + payload).ljust(64, b"\0"))
