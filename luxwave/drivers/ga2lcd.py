"""Lian Li Galahad II LCD AIO (USB 0416:7395): pump-head ring LED.

HID report ID 0x01 (64 B): `01 83 <len u32 BE=19> 00 03 <level> 00 R G B 00..` (docs/ga2-lcd.md).
level 04/03/02 = 100/75/50 %. Only static color is decoded so far.
"""
import glob
import os

from .base import Device, State, cap460, scale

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
    effects = ["static", "off"]
    max_colors = 1
    planned = ["breathing", "rainbow", "spectrum"]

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

    def apply(self, state: State):
        effect = self.pick_effect(state.effect)
        if effect == "off":
            r = g = b = 0
        else:
            r, g, b = cap460(scale(state.led_rgb()[0], max(state.brightness, 1)))
        payload = bytes([0x00, 0x03, 0x04, 0x00, r, g, b]) + bytes(12)
        report = (bytes([0x01, 0x83]) + len(payload).to_bytes(4, "big") + payload).ljust(64, b"\0")
        fd = os.open(_hidraw(), os.O_RDWR)
        try:
            os.write(fd, report)
        finally:
            os.close(fd)
