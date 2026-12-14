"""Fan control for the Lian Li Uni Hub SL, AL, SL V2, AL V2 and SL V2 v0.5 — experimental.

Not yet tested with LuxWave on real hardware, so the engine leaves these hubs alone until the owner turns
experimental fan control on. Lighting for these hubs keeps coming from OpenRGB (LuxWave's built-in bridge).

The fan commands come from uni-sync (MIT, https://github.com/EightB1ts/uni-sync) and match what we captured
from L-Connect on the SL-Infinity (docs/sl-infinity.md):
- `e0 10 <reg> XY` per port: X = the port's bit, Y = the same bit to follow the motherboard, 0 for manual.
- `e0 2P 00 VV` sets port P+1's speed: VV = target RPM / step, from the hub's RPM range.
Sent as HID output reports (like uni-sync and OpenRGB). These hubs have no known RPM read-back yet.
"""
from ._hid import hid

from .base import Device

VID = 0x0CF2
# pid -> (model, sync register, lowest RPM, highest RPM, RPM per step)   (from uni-sync)
MODELS = {
    0xA100: ("Uni Hub SL", 0x31, 800, 1900, 19),
    0xA101: ("Uni Hub AL", 0x42, 800, 1900, 19),
    0xA103: ("Uni Hub SL V2", 0x62, 250, 2000, 20),
    0xA104: ("Uni Hub AL V2", 0x62, 250, 2000, 20),
    0xA105: ("Uni Hub SL V2 v0.5", 0x62, 250, 2000, 20),
}


def speed_byte(pid, duty):
    _m, _r, lo, hi, step = MODELS[pid]
    duty = max(0, min(100, int(duty)))
    return int(lo + (hi - lo) * duty / 100) // step


class UniHubFans(Device):
    driver = "unihub"
    name = "Fan hub"
    icon = "weather-windy-symbolic"
    status = "experimental"
    lighting = False                  # lighting comes from OpenRGB; this driver only does fans
    effects = []
    credit = "Fan commands from uni-sync (MIT) by EightB1ts"
    cooling = {str(p): (f"Port {p} fans", "fan", None) for p in range(1, 5)}

    @classmethod
    def match(cls, usb, board):
        return usb.vid == VID and usb.pid in MODELS

    @property
    def vendor(self):
        return f"Lian Li {MODELS[self.usb.pid][0]}" if self.usb else "Lian Li Uni Hub"

    def describe(self):
        return "Fan control (experimental) — lighting comes from OpenRGB"

    def _open(self):
        for d in hid.enumerate(VID, self.usb.pid):
            if d.get("usage_page") == 0xFF72 or d.get("interface_number") == 1:
                dev = hid.device()
                dev.open_path(d["path"])
                return dev
        raise RuntimeError("hub not found")

    def set_cooling(self, channel, duty):
        port = int(channel)
        bit = 1 << (port - 1)
        reg = MODELS[self.usb.pid][1]
        dev = self._open()
        try:
            dev.write(bytes([0xE0, 0x10, reg, bit << 4 | (bit if duty is None else 0)]))
            if duty is not None:
                dev.write(bytes([0xE0, 0x20 + port - 1, 0x00, speed_byte(self.usb.pid, duty)]))
        finally:
            dev.close()
