"""OpenRGB bridge: everything OpenRGB supports (keyboards, mice, RAM, GPUs, …) becomes a LuxWave device.

LuxWave runs its own headless OpenRGB server with a private config folder and port, so the user's
own OpenRGB setup is untouched. Detectors for hardware that LuxWave drives natively are switched
off in that config, so the two never fight (e.g. OpenRGB's MSI init turns the dragon LEDs off).
"""
import copy
import json
import os
import shutil
import socket
import subprocess
import time

from .base import Device, State

PORT = 6743
CONF_DIR = os.path.join(os.environ.get("XDG_CONFIG_HOME", os.path.expanduser("~/.config")), "luxwave", "openrgb")

# OpenRGB mode names (lowercase) for each shared effect, best match first. Only real matches: a device without
# a true lightning or starlight mode gets LuxWave's own (SOFT, drawn in its Direct mode), not "Flashing" (a blink).
SOFT = ["lightning", "starlight"]

MODE_NAMES = {
    "off": ["off"],
    "static": ["static", "direct", "custom"],
    "breathing": ["breathing", "breathing random"],
    "rainbow": ["rainbow wave", "wave", "rainbow", "color wave", "spectrum wave"],
    "spectrum": ["spectrum cycle", "spectrum", "color cycle", "cycle"],
    "meteor": ["meteor"], "fire": ["fire"], "lightning": ["lightning"],
    "color_ring": ["color ring"], "runway": ["runway"], "tide": ["tide"], "mixing": ["mixing"],
    "stack": ["stack"], "neon": ["neon"], "tunnel": ["tunnel"], "staggered": ["staggered"],
    "reactive": ["reactive", "ripple"], "starlight": ["starlight", "twinkle"],
    "chase": ["chase", "chase fade", "running"],
}


def _port_open():
    try:
        with socket.create_connection(("127.0.0.1", PORT), timeout=0.3):
            return True
    except OSError:
        return False


class OpenRGBService:
    """Starts (if needed) and connects to LuxWave's private OpenRGB server."""

    def __init__(self, skip_detectors=()):
        self.skip = set(skip_detectors)
        self.proc = None
        self.client = None

    def _write_config(self):
        os.makedirs(CONF_DIR, exist_ok=True)
        path = os.path.join(CONF_DIR, "OpenRGB.json")
        try:
            with open(path) as f:
                conf = json.load(f)
        except (OSError, ValueError):
            conf = {}
        det = conf.setdefault("Detectors", {}).setdefault("detectors", {})
        for name in self.skip:
            det[name] = False
        with open(path, "w") as f:
            json.dump(conf, f, indent=4)

    def start(self, timeout=40, spawn=True):
        """spawn=False: only connect to a server someone else (the engine) started."""
        if not shutil.which("openrgb"):
            raise RuntimeError("OpenRGB is not installed")
        if spawn and not _port_open():
            self._write_config()
            self.proc = subprocess.Popen(
                ["openrgb", "--server", "--server-port", str(PORT), "--config", CONF_DIR, "--noautoconnect"],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        from openrgb import OpenRGBClient
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if _port_open():
                try:
                    self.client = OpenRGBClient("127.0.0.1", PORT, "LuxWave")
                    break
                except (OSError, ConnectionError, TimeoutError):
                    pass
            time.sleep(0.5)
        if not self.client:
            raise RuntimeError("OpenRGB server did not start")
        # Detection keeps running after the server opens; wait until the device list settles.
        last, stable = -1, 0
        while time.monotonic() < deadline and stable < 10:  # unchanged for 5 s = detection done
            self.client.update()
            n = len(self.client.devices)
            stable = stable + 1 if n == last else 0
            last = n
            time.sleep(0.5)
        return self.client

    def reconnect(self):
        """The SDK client drops for good after one timeout; open a fresh connection."""
        from openrgb import OpenRGBClient
        try:
            self.client.disconnect()
        except Exception:
            pass
        self.client = OpenRGBClient("127.0.0.1", PORT, "LuxWave")
        return self.client

    def stop(self):
        try:
            if self.client:
                self.client.disconnect()
        except Exception:
            pass
        if self.proc:
            self.proc.terminate()
            try:
                self.proc.wait(5)
            except subprocess.TimeoutExpired:
                self.proc.kill()


class OpenRGBDevice(Device):
    driver = "openrgb"
    status = "verified"   # OpenRGB's own support level

    ICONS = {"keyboard": "input-keyboard-symbolic", "mouse": "input-mouse-symbolic",
             "headset": "audio-headphones-symbolic", "dram": "drive-harddisk-solidstate-symbolic",
             "gpu": "video-display-symbolic", "motherboard": "computer-symbolic",
             "cooler": "weather-windy-symbolic", "ledstrip": "weather-clear-symbolic"}

    def __init__(self, orgb_dev, service, vidpid=None):
        super().__init__(None, None)
        self.dev = orgb_dev
        self.service = service
        self.vidpid = vidpid
        self._modes = {m.name.lower(): m for m in orgb_dev.modes}
        self.effects = [e for e, names in MODE_NAMES.items() if self._find(e)]
        if "static" not in self.effects:
            self.effects.insert(0, "static")
        self.soft_effects = [e for e in SOFT if e not in self.effects and "direct" in self._modes]
        self.effects += self.soft_effects
        if "off" not in self.effects:
            self.effects.append("off")
        self._direct = False
        cmax = max([m.colors_max or 0 for m in orgb_dev.modes] + [1])
        self.max_colors = max(1, min(cmax, 4))
        dtype = getattr(orgb_dev.type, "name", str(orgb_dev.type)).lower()
        self.icon = self.ICONS.get(dtype, "applications-graphics-symbolic")
        self.kind = dtype

    def _find(self, effect):
        for n in MODE_NAMES.get(effect, []):
            if n in self._modes:
                return self._modes[n]
        return None

    @property
    def id(self):
        serial = (getattr(self.dev.metadata, "serial", "") or "").strip()
        loc = (getattr(self.dev.metadata, "location", "") or "").strip()
        if "address" in loc:          # I2C bus numbers can change between boots; the address doesn't
            loc = loc[loc.index("address"):]
        where = serial or loc
        return f"openrgb:{self.dev.name}:{where}"

    @property
    def name(self):
        return "RAM stick" if self.kind == "dram" else self.dev.name

    @property
    def vendor(self):
        return (getattr(self.dev.metadata, "vendor", "") or "") + "  ·  via OpenRGB"

    def describe(self):
        return f"{self.kind.capitalize()} · {len(self.dev.leds)} LEDs"

    def frame(self, state: State, t: float):
        """One frame of a soft effect, painted LED by LED in the device's Direct mode."""
        from openrgb.utils import RGBColor
        from .. import soft_effects
        if not self._direct:
            self._send(copy.deepcopy(self._modes["direct"]), None)
            self._direct = True
        k = state.brightness / 100
        colors = [tuple(int(c * k) for c in rgb) for rgb in state.led_rgb()]
        leds = soft_effects.frame(state.effect, t, state.speed, colors, len(self.dev.leds))
        self.dev.set_colors([RGBColor(*c) for c in leds], fast=True)

    def apply(self, state: State):
        from openrgb.utils import ModeColors, ModeFlags, RGBColor
        self._direct = False
        effect = self.pick_effect(state.effect)
        mode = self._find(effect)
        colors = [RGBColor(*c) for c in state.led_rgb()]
        k = state.brightness / 100
        if effect == "off" and mode is None:
            mode = self._find("static")
            colors = [RGBColor(0, 0, 0)]
        if mode is None:
            return
        m = copy.deepcopy(mode)
        has_bri = ModeFlags.HAS_BRIGHTNESS in m.flags and m.brightness_max is not None
        if not has_bri:  # fold brightness into the colors
            colors = [RGBColor(int(c.red * k), int(c.green * k), int(c.blue * k)) for c in colors]
        else:
            m.brightness = round(m.brightness_min + (m.brightness_max - m.brightness_min) * k)
        if ModeFlags.HAS_SPEED in m.flags and m.speed_max is not None:
            m.speed = round(m.speed_min + (m.speed_max - m.speed_min) * state.speed / 4)
        if ModeFlags.HAS_MODE_SPECIFIC_COLOR in m.flags and m.colors_max:
            n = max(m.colors_min or 1, min(len(colors), m.colors_max))
            m.colors = [colors[i % len(colors)] for i in range(n)]
        if m.color_mode == ModeColors.MODE_SPECIFIC and not (ModeFlags.HAS_MODE_SPECIFIC_COLOR in m.flags):
            m.color_mode = ModeColors.NONE
        per_led = m.color_mode == ModeColors.PER_LED or (
            ModeFlags.HAS_PER_LED_COLOR in m.flags and effect in ("static", "off"))
        try:
            self._send(m, colors[0] if per_led else None)
        except Exception:
            # one retry on a fresh connection (the SDK client never recovers by itself)
            client = self.service.reconnect()
            self.dev = next(d for d in client.devices if d.id == self.dev.id and d.name == self.dev.name)
            self._send(m, colors[0] if per_led else None)

    def _send(self, mode, color):
        """Send the mode without openrgb-python's read-back loop (that read is what timed out)."""
        from openrgb.utils import PacketType
        comms = self.dev.comms
        data = mode.pack(comms._protocol_version)
        comms.send_header(self.dev.id, PacketType.RGBCONTROLLER_UPDATEMODE, len(data))
        comms.send_data(data)
        # openrgb-python only sends colors if its *cached* mode takes them; we skipped its
        # read-back, so update the cache ourselves or colors get silently dropped.
        self.dev.active_mode = mode.id
        if color is not None:
            self.dev.set_color(color, fast=True)


def _vidpid_for_location(loc):
    """'HID: /dev/hidraw5' -> 'vvvv:pppp' (so bridged devices drop out of the unsupported list)."""
    if "hidraw" not in (loc or ""):
        return None
    node = loc.split("/dev/")[-1].strip()
    try:
        for line in open(f"/sys/class/hidraw/{node}/device/uevent"):
            if line.startswith("HID_ID="):
                _, v, p = line.strip().split("=")[1].split(":")
                return f"{int(v, 16):04x}:{int(p, 16):04x}"
    except OSError:
        pass
    return None


def bridge_devices(service):
    client = service.client
    out = []
    for d in client.devices:
        out.append(OpenRGBDevice(d, service, _vidpid_for_location(getattr(d.metadata, "location", ""))))
    return out
