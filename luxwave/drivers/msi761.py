"""MSI Mystic Light "761" motherboard controller (USB 0db0:0076), driven directly.

Settings block = feature report 0x50 (290 B): 18 rows x 16 B + save flag (always 0: never flashed).
Row bytes: 1 mode, 2-13 up to 4 colors, 14 color count - 1, 15 opt2, 16 LED count.
opt2 = 0x80 sync | 0x40 direction | 0x20 user colors | brightness(0-5) << 2 | speed(0-2).

Row 17 with the sync bit drives the onboard LEDs and every ARGB header row that also has the
sync bit (MSI Center's "Select all"). Confirmed on MS-7E49 (docs/msi-mystic-light.md).
"""
import hid

from .base import Device, State, cap460, scale

VID, PID = 0x0DB0, 0x0076

HW_MODE = {"off": 0x00, "rainbow": 0x01, "static": 0x02, "fire": 0x03, "breathing": 0x04,
           "color_ring": 0x05, "lightning": 0x06, "meteor": 0x08}
DIRECT = 0x09
RAINBOW = [(0xFF, 0, 0), (0, 0xFF, 0), (0, 0, 0xFF), (0xFF, 0xFF, 0xFF)]
ROW_OFF = bytes([DIRECT] + [0] * 13 + [0x94, 0x1E])
FOLLOW = bytes([0x01] + [0] * 12 + [0x03, 0x94, 0x1E])  # sync bit set: follow row 17

# Board profiles: which rows exist. Rows 0-3 = JARGB 1-3 + JAF on every 761 board.
PROFILES = {
    "MS-7E49": {"label": "MPG X870E CARBON WIFI", "onboard": True, "verified": True},
}
DEFAULT_PROFILE = {"label": None, "onboard": True, "verified": False}


def _profile(board):
    name = (board or {}).get("name", "")
    for key, prof in PROFILES.items():
        if key in name:
            return prof
    return DEFAULT_PROFILE


class MSI761(Device):
    driver = "msi761"
    icon = "computer-symbolic"
    effects = ["rainbow", "static", "breathing", "fire", "lightning", "meteor", "color_ring", "off"]
    max_colors = 1
    openrgb_detectors = ["MSI Mystic Light Common", "MSI Mystic Light X870"]

    @classmethod
    def match(cls, usb, board):
        return usb.vid == VID and usb.pid == PID

    def __init__(self, usb=None, board=None):
        super().__init__(usb, board)
        self.profile = _profile(board)
        self.status = "verified" if self.profile["verified"] else "experimental"

    @property
    def name(self):
        return "Motherboard lighting"

    @property
    def vendor(self):
        return "MSI " + ((self.board or {}).get("name") or "Mystic Light")

    def describe(self):
        return "Onboard LEDs + ARGB headers (JARGB 1–3)"

    def _open(self):
        dev = hid.device()
        dev.open(VID, PID)
        return dev

    @staticmethod
    def _out(dev, cmd, b6=0, b7=0):
        buf = bytearray(64)
        buf[0], buf[1], buf[6], buf[7] = 0x01, cmd, b6, b7
        dev.write(bytes(buf))
        return bytes(dev.read(64, timeout_ms=50) or b"")

    def _prepare(self, dev):
        r = self._out(dev, 0xBA)
        if len(r) > 6 and r[1] == 0x5A and r[6] == 0:
            self._out(dev, 0xBB, 1)
        for port in range(4):
            self._out(dev, 0x84, port, 0)

    def block(self, state: State):
        effect = self.pick_effect(state.effect)
        rainbow = effect in ("rainbow", "fire")
        colors = RAINBOW if rainbow else [cap460(scale(c, 100)) for c in state.led_rgb()[:4]]
        flat = [v for rgb in (colors + [(0, 0, 0)] * 4)[:4] for v in rgb]
        bri = max(0, min(5, round(state.brightness / 20)))
        spd = min(2, round(state.speed / 2))
        opt1 = 0x03 if rainbow else max(len(colors) - 1, 0)
        opt2 = 0x80 | (0 if rainbow else 0x20) | (bri << 2) | spd
        onboard = bytes([HW_MODE[effect]] + flat + [opt1, opt2, 0x1E])
        rows = [ROW_OFF] * 18
        rows[0] = rows[1] = rows[2] = FOLLOW
        for i in range(11, 17):
            rows[i] = bytes(16)
        rows[17] = onboard
        data = bytes([0x50]) + b"".join(rows) + b"\x00"
        assert len(data) == 290
        return data

    def apply(self, state: State):
        dev = self._open()
        try:
            self._prepare(dev)
            dev.send_feature_report(self.block(state))
        finally:
            dev.close()
