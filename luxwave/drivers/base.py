"""Common driver model.

Every driver turns one detected piece of hardware into a Device. The UI only talks to Device:
it never knows about USB reports. A device lists which effects it supports from the shared
EFFECTS vocabulary, so one "Sync all" choice can be mapped onto every device.
"""
from dataclasses import dataclass, field

# Shared effect vocabulary: key -> (label, uses_colors, uses_speed)
EFFECTS = {
    "off":        ("Off", False, False),
    "static":     ("Static", True, False),
    "breathing":  ("Breathing", True, True),
    "rainbow":    ("Rainbow wave", False, True),
    "spectrum":   ("Color cycle", False, True),
    "meteor":     ("Meteor", True, True),
    "fire":       ("Fire", False, True),
    "lightning":  ("Lightning", True, True),
    "color_ring": ("Color ring", True, True),
    "runway":     ("Runway", True, True),
    "tide":       ("Tide", True, True),
    "mixing":     ("Mixing", True, True),
    "stack":      ("Stack", True, True),
    "neon":       ("Neon", False, True),
    "tunnel":     ("Tunnel", True, True),
    "staggered":  ("Staggered", True, True),
    "reactive":   ("Reactive", True, True),
    "starlight":  ("Starlight", True, True),
    "chase":      ("Chase", True, True),
}

# When a synced effect isn't supported, fall back in this order.
FALLBACK = ["rainbow", "spectrum", "breathing", "static"]

LED_SUM_LIMIT = 460  # Lian Li's per-LED limit, also safe for everything else


def cap460(rgb):
    r, g, b = rgb
    s = r + g + b
    if s > LED_SUM_LIMIT:
        k = LED_SUM_LIMIT / s
        r, g, b = int(r * k), int(g * k), int(b * k)
    return r, g, b


def hex_to_rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def scale(rgb, pct):
    return tuple(int(c * pct / 100) for c in rgb)


@dataclass
class State:
    effect: str = "rainbow"
    colors: list = field(default_factory=lambda: ["#a000ff"])
    speed: int = 2          # 0 slowest .. 4 fastest
    brightness: int = 100   # 0..100

    def rgb(self):
        """Colors as chosen on screen (sRGB). Use for previews."""
        return [hex_to_rgb(c) for c in self.colors] or [(255, 255, 255)]

    def led_rgb(self):
        """Colors for LEDs. LEDs are linear while screens are gamma-encoded, so a screen color sent
        raw looks washed out (a little blue turns red into pink). Convert sRGB -> linear light."""
        return [tuple(round(255 * (v / 255) ** 2.2) for v in c) for c in self.rgb()]


@dataclass
class Setting:
    """A per-device option shown in the UI (e.g. fans per port)."""
    key: str
    label: str
    kind: str            # "int" | "text"
    default: object
    minimum: int = 0
    maximum: int = 0
    help: str = ""


class Device:
    driver = "base"
    icon = "applications-graphics-symbolic"
    status = "experimental"          # "verified" once tested on real hardware
    effects = ["static", "off"]
    max_colors = 1
    settings: list = []
    openrgb_detectors: list = []   # OpenRGB detectors to switch off when this driver is active
    planned: list = []             # effects being decoded for this device (shown as "coming soon")

    def __init__(self, usb=None, board=None):
        self.usb = usb
        self.board = board
        self.options = {s.key: s.default for s in self.settings}

    # identity
    @property
    def id(self):
        return f"{self.driver}:{self.usb.vid:04x}:{self.usb.pid:04x}" if self.usb else self.driver

    @property
    def name(self):
        return "Device"

    @property
    def vendor(self):
        return ""

    def describe(self):
        """One line: what this device lights."""
        return ""

    def pick_effect(self, effect):
        if effect in self.effects:
            return effect
        for e in FALLBACK:
            if e in self.effects:
                return e
        return self.effects[0]

    # hardware (called from a worker thread)
    def apply(self, state: State):
        raise NotImplementedError

    def identify(self):
        self.apply(State(effect="static", colors=["#ffffff"], brightness=100))
