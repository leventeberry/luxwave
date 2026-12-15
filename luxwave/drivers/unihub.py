"""Fan control for the Lian Li Uni Hub SL, AL, SL V2, AL V2, SL Redragon and SL-Infinity N — experimental.

Not yet tested with LuxWave on real hardware, so the engine leaves these hubs alone until the owner turns
experimental fan control on. Lighting for these hubs keeps coming from OpenRGB (LuxWave's built-in bridge).

Protocol facts from FanControl.LianLi's notes (https://github.com/lewisgibson/FanControl.LianLi, MIT), which
were checked against L-Connect 3, and from uni-sync (https://github.com/EightB1ts/uni-sync, MIT). They match
what we captured on the SL-Infinity (docs/sl-infinity.md). All commands are FEATURE reports, like L-Connect:
- `e0 10 <reg> XY` per port: X = the port's bit, Y = the same bit to follow the motherboard, 0 for manual.
- `e0 2P 00 DD` sets port P+1's duty %: sent as-is on the first-generation hubs, at least 10 on the V2 ones.
- RPM: `e0 50 00`, then input report 0xE0: u16 big-endian per port, from a model-dependent offset.
"""
import time

from ._hid import hid

from .base import Device

# pid -> (model, sync register, duty floored at 10?, RPM offset)
MODELS = {
    0xA100: ("Uni Hub SL", 0x31, False, 1),
    0xA101: ("Uni Hub AL", 0x42, False, 1),
    0xA106: ("Uni Hub SL Redragon", 0x31, False, 1),
    0xA103: ("Uni Hub SL V2", 0x62, True, 2),
    0xA104: ("Uni Hub AL V2", 0x62, True, 2),
    0xA105: ("Uni Hub SL V2 v0.5", 0x62, True, 2),
    0x5254: ("Uni Hub SL-Infinity N", 0x62, True, 1),
}
VID = 0x0CF2
MAX_RPM = 6000              # anything higher is a stale buffer (e.g. ~50000 after a power cycle)


def duty_byte(pid, duty):
    d = max(0, min(100, int(duty)))
    return (1 if d == 0 else max(10, d)) if MODELS[pid][2] else d


class UniHubFans(Device):
    driver = "unihub"
    name = "Fan hub"
    icon = "weather-windy-symbolic"
    status = "experimental"
    lighting = False                  # lighting comes from OpenRGB; this driver only does fans
    effects = []
    credit = "Protocol from FanControl.LianLi and uni-sync (both MIT)"

    def __init__(self, usb=None, board=None):
        super().__init__(usb, board)
        tag = f"hub{usb.pid:04x}" if usb else "hub"
        self.cooling = {str(p): (f"Port {p} fans", "fan", f"{tag}.fan{p}.rpm") for p in range(1, 5)}
        self._last = {}

    @classmethod
    def match(cls, usb, board):
        return usb.vid == VID and usb.pid in MODELS

    @property
    def vendor(self):
        return f"Lian Li {MODELS[self.usb.pid][0]}" if self.usb else "Lian Li Uni Hub"

    def describe(self):
        return "Fan control (experimental) — lighting comes from OpenRGB"

    def _open(self):
        for d in hid.enumerate(self.usb.vid, self.usb.pid):
            if d.get("usage_page") == 0xFF72 or d.get("interface_number") == 1:
                dev = hid.device()
                dev.open_path(d["path"])
                return dev
        raise RuntimeError("hub not found")

    def _cmd(self, dev, *b):
        dev.send_feature_report(bytes([0xE0, *b]).ljust(7, b"\0"))
        time.sleep(0.02)

    def read_cooling(self):
        off = MODELS[self.usb.pid][3]
        dev = self._open()
        try:
            self._cmd(dev, 0x50, 0x00)
            r = bytes(dev.get_input_report(0xE0, 65))
        finally:
            dev.close()
        for p in range(1, 5):
            i = off + (p - 1) * 2
            rpm = int.from_bytes(r[i:i + 2], "big")
            if rpm <= MAX_RPM:                         # otherwise keep the last good value
                self._last[self.cooling[str(p)][2]] = rpm
        return dict(self._last)

    def set_cooling(self, channel, duty):
        port = int(channel)
        bit = 1 << (port - 1)
        reg = MODELS[self.usb.pid][1]
        dev = self._open()
        try:
            if duty is None:
                self._cmd(dev, 0x10, reg, bit << 4 | bit)
            else:
                self._cmd(dev, 0x10, reg, bit << 4)
                self._cmd(dev, 0x20 + port - 1, 0x00, duty_byte(self.usb.pid, duty))
        finally:
            dev.close()
