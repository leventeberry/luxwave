"""Common driver model.

Every driver turns one detected piece of hardware into a Device. The UI only talks to Device:
it never knows about USB reports. A device lists which effects it supports from the shared
EFFECTS vocabulary, so one "Sync all" choice can be mapped onto every device.
"""
import colorsys
import math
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
    "ticker":     ("Ticker tape", True, True),
    "fluctuation": ("Fluctuation", True, True),
    "transmit":   ("Transmit", True, True),
    "starry":     ("Starry night", True, True),
    # Strimer Wireless effects (L-Connect's own animations; they use their built-in colors)
    "gradient":   ("Gradient ribbon", False, True),
    "color_transfer": ("Color transfer", False, True),
    "fade_out":   ("Fade out", False, True),
    "contest":    ("Contest", False, True),
    "cross_over": ("Cross over", False, True),
    "bullet_stack": ("Bullet stack", False, True),
    "parallel":   ("Parallel", False, True),
    "shock_wave": ("Shock wave", False, True),
    "ripple":     ("Ripple", False, True),
    "drizzle":    ("Drizzle", False, True),
    "endless":    ("Endless", False, True),
    "shuttle_run": ("Shuttle run", False, True),
    "river":      ("River", False, True),
    "hourglass":  ("Hourglass", False, True),
    "pioneer":    ("Pioneer", False, True),
    "electric":   ("Electric current", False, True),
    "transform":  ("Transformation", False, True),
    "snooker":    ("Snooker", False, True),
    "ping_pong":  ("Ping-pong", False, True),
    "blow_up":    ("Blow up", False, True),
}

# When a synced effect isn't supported, fall back in this order (calm effects first try a calm look).
FALLBACK = ["rainbow", "spectrum", "breathing", "static"]
CLOSEST = {"starlight": ["starry", "breathing"], "starry": ["starlight", "breathing"],
           "lightning": ["breathing", "static"]}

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
    usb_id = None                    # (vid, pid) this driver handles
    name = "Device"
    vendor = ""
    description = ""                 # one line: what this device lights
    vidpid = None                    # "vvvv:pppp" for devices without a UsbDevice (OpenRGB)
    icon = "applications-graphics-symbolic"
    status = "experimental"          # "verified" once tested on real hardware
    effects = ["static", "off"]
    max_colors = 1
    settings: list = []
    openrgb_detectors: list = []   # OpenRGB detectors to switch off when this driver is active
    planned: list = []             # effects being decoded for this device (shown as "coming soon")
    soft_effects: list = []        # effects LuxWave animates itself (frame() ~30x/s from the engine)
    lighting = True                # False for non-light devices (an LCD screen, a fans-only hub)
    screen = False                 # True for an AIO LCD screen (gets the AIO screen page)
    credit = ""                    # where an experimental driver's protocol came from
    preset_colors: set = set()     # effects that ignore the chosen colors (built into the device)
    previews: dict = {}            # effect -> preview to draw instead of the standard one (from captures)
    cooling: dict = {}             # channel -> (label, "fan" | "pump", sensor key for its RPM)

    def __init__(self, usb=None, board=None):
        self.usb = usb
        self.board = board
        self.options = {s.key: s.default for s in self.settings}

    @classmethod
    def match(cls, usb, board):
        return cls.usb_id is not None and (usb.vid, usb.pid) == cls.usb_id

    # identity
    @property
    def id(self):
        return f"{self.driver}:{self.usb.vid:04x}:{self.usb.pid:04x}" if self.usb else self.driver

    def describe(self):
        return self.description

    def pick_effect(self, effect):
        if effect in self.effects:
            return effect
        for e in CLOSEST.get(effect, []) + FALLBACK:
            if e in self.effects:
                return e
        return self.effects[0]

    # hardware (called from a worker thread)
    def apply(self, state: State):
        raise NotImplementedError

    def frame(self, state: State, t: float):
        """One animation frame for a soft effect (called by the engine)."""
        raise NotImplementedError

    # fan / pump control (only for devices with `cooling` channels)
    def read_cooling(self):
        """Sensor values this device measures, e.g. {"fan1.rpm": 1245, "liquid.temp": 29.0}."""
        return {}

    def set_cooling(self, channel, duty):
        """duty % (int) to take control, or None to hand the channel back to the motherboard."""
        raise NotImplementedError

    def identify(self):
        self.apply(State(effect="static", colors=["#ffffff"], brightness=100))


BREATH_PERIOD = [10.0, 8.0, 6.5, 5.0, 4.0]  # seconds per breath, speed 0..4 (fastest = calm 4 s)
CYCLE_PERIOD = [24.0, 16.0, 10.0, 6.0, 3.5]  # seconds per full hue cycle


def soft_color(state: State, t: float):
    """Single-color animation for devices that can only show one color at a time. Returns LED rgb."""
    spd = max(0, min(4, state.speed))
    k = state.brightness / 100
    if state.effect == "breathing":
        period = BREATH_PERIOD[spd]
        cols = state.led_rgb()
        r, g, b = cols[int(t / period) % len(cols)]
        level = 0.03 + 0.97 * (1 - math.cos(2 * math.pi * (t % period) / period)) / 2
        return tuple(int(c * level * k) for c in (r, g, b))
    if state.effect in ("rainbow", "spectrum"):
        r, g, b = colorsys.hsv_to_rgb((t / CYCLE_PERIOD[spd]) % 1.0, 1.0, 1.0)
        return tuple(int(255 * (c ** 2.2) * k) for c in (r, g, b))   # gamma, like led_rgb()
    return scale(state.led_rgb()[0], state.brightness)
