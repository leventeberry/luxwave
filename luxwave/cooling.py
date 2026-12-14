"""Fan and pump speed control: curves, presets and the safety rules (no hardware here).

Hardware facts that shape this (docs/sl-infinity.md, docs/ga2-lcd.md):
- The hub and the pump hold the last speed they were given forever; neither falls back by itself.
  So LuxWave is the safety net: it hands everything back to the motherboard when it stops, when a
  temperature can't be read, and never goes below the floors below.
"""
FAN_FLOOR, PUMP_FLOOR = 25, 50          # % — never slower than this
EMERGENCY_C = 90                        # CPU at or above this: everything to 100 %
MODES = ["motherboard", "quiet", "balanced", "performance", "custom", "fixed"]
SOURCES = {"cpu": "cpu.temp", "gpu": "gpu.temp", "liquid": "liquid.temp"}

# (temperature °C, duty %) points; linear in between, flat outside
CURVES = {
    "fan": {
        "quiet":       [(30, 25), (50, 30), (65, 45), (75, 65), (85, 100)],
        "balanced":    [(30, 30), (50, 40), (65, 60), (75, 80), (85, 100)],
        "performance": [(30, 45), (50, 60), (65, 80), (75, 100)],
    },
    "pump": {
        "quiet":       [(30, 50), (60, 60), (75, 80), (85, 100)],
        "balanced":    [(30, 60), (60, 75), (75, 100)],
        "performance": [(30, 80), (60, 100)],
    },
}


def curve_duty(points, temp):
    if temp <= points[0][0]:
        return points[0][1]
    for (t0, d0), (t1, d1) in zip(points, points[1:]):
        if temp <= t1:
            return d0 + (d1 - d0) * (temp - t0) / (t1 - t0)
    return points[-1][1]


def target(kind, cfg, values):
    """Duty % to send for one channel, or None = hand it to the motherboard.
    kind: "fan" | "pump"; cfg: {"mode", "duty", "source"}; values: sensor values (cpu.temp, …)."""
    mode = cfg.get("mode", "motherboard")
    if mode not in MODES or mode == "motherboard":
        return None
    cpu = values.get("cpu.temp")
    if not isinstance(cpu, (int, float)):
        return None                                     # can't see the CPU temperature: don't guess
    floor = PUMP_FLOOR if kind == "pump" else FAN_FLOOR
    if cpu >= EMERGENCY_C:
        return 100
    if mode == "fixed":
        duty = float(cfg.get("duty", 60))
    else:
        temp = values.get(SOURCES.get(cfg.get("source", "cpu"), "cpu.temp"))
        if not isinstance(temp, (int, float)):
            return None
        duty = curve_duty(points(kind, cfg), temp)
    return round(max(floor, min(100, duty)))


def points(kind, cfg):
    """The curve a channel follows: the user's own points (Custom) or a preset's."""
    mode = cfg.get("mode", "balanced")
    if mode == "custom":
        pts = sorted((float(t), float(d)) for t, d in cfg.get("points") or [] if 0 <= float(d) <= 100)
        if len(pts) >= 2:
            return pts
    return CURVES[kind].get(mode, CURVES[kind]["balanced"])


class Smoother:
    """Ramp quickly when speeding up, slowly when slowing down, so fans don't rev up and down."""

    def __init__(self, up=15, down=3):
        self.up, self.down, self.last = up, down, {}

    def __call__(self, key, duty):
        if duty is None:
            self.last.pop(key, None)
            return None
        prev = self.last.get(key, duty)
        step = max(-self.down, min(self.up, duty - prev))
        if duty >= 100:
            step = duty - prev                          # full speed right away
        self.last[key] = round(prev + step)
        return self.last[key]
