"""Lian Li Galahad II LCD AIO (USB 0416:7395): pump-head ring LED.

HID report ID 0x01 (64 B): `01 83 <len u32 BE=19> 00 03 <level> 00 R G B 00..` (docs/ga2-lcd.md).
level 04/03/02 = 100/75/50 %. Only static color exists in hardware; breathing and color cycles are
animated by Luxwave (one 64-byte report per frame).
"""
import glob
import os

from .base import Device, State, cap460, scale, soft_color

VID, PID = 0x0416, 0x7395


def _hidraw():
    for h in glob.glob("/sys/class/hidraw/hidraw*"):
        with open(f"{h}/device/uevent") as f:
            if f"{VID:08X}:{PID:08X}" in f.read().upper():
                return "/dev/" + os.path.basename(h)
    raise RuntimeError("AIO not found")


class GalahadLCD(Device):
    driver = "ga2lcd"
    icon = "weather-clear-symbolic"
    status = "verified"
    effects = ["static", "breathing", "rainbow", "spectrum", "off"]
    soft_effects = ["breathing", "rainbow", "spectrum"]
    max_colors = 4
    planned = []

    def __init__(self, usb=None, board=None):
        super().__init__(usb, board)
        self._fd = None

    @classmethod
    def match(cls, usb, board):
        return usb.vid == VID and usb.pid == PID

    @property
    def name(self):
        return "AIO pump ring"

    @property
    def vendor(self):
        return "Lian Li Galahad II LCD"

    def describe(self):
        return "Ring around the pump screen"

    def _write(self, rgb):
        r, g, b = cap460(rgb)
        payload = bytes([0x00, 0x03, 0x04, 0x00, r, g, b]) + bytes(12)
        report = (bytes([0x01, 0x83]) + len(payload).to_bytes(4, "big") + payload).ljust(64, b"\0")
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

    def apply(self, state: State):
        effect = self.pick_effect(state.effect)
        if effect == "off":
            self._write((0, 0, 0))
        else:
            self._write(scale(state.led_rgb()[0], max(state.brightness, 1)))

    def frame(self, state: State, t: float):
        self._write(soft_color(state, t))
