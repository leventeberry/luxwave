"""Lightning and starlight drawn by LuxWave itself, for devices without a real version of them.

Pure functions of time, so the app's previews and the LEDs (animated by the engine ~30x/s) show the same thing.
`x` is a position 0..1 along the device; results are (level 0..1, white 0..1) or (level, colour index).
"""
import math
import random

STRIKE_GAP = [6.0, 4.5, 3.2, 2.2, 1.4]     # average seconds between lightning strikes, speed 0..4
TWINKLE = [7.0, 5.5, 4.2, 3.2, 2.4]        # seconds per twinkle cycle, speed 0..4
SKY = 0.04                                 # how bright the "night sky" between strikes / stars is


def _r(*key):
    """Deterministic random 0..1 for a tuple of ints (same answer in the app and the engine)."""
    h = 0
    for k in key:
        h = (h * 1000003 + int(k)) & 0xFFFFFFFF
    return random.Random(h).random()


def _pulse(dt, width):
    return math.exp(-((dt / width) ** 2)) if dt > -3 * width else 0.0


def lightning(t, speed, x):
    """Dark sky, then a strike: a bright flash, a flicker or two, and a fading afterglow."""
    gap = STRIKE_GAP[max(0, min(4, speed))]
    slot = int(t // gap)
    level, white = SKY, 0.0
    for s in (slot - 1, slot):
        start = s * gap + _r(s, 1) * gap * 0.6
        dt = t - start
        if dt < -0.1 or dt > 1.2:
            continue
        origin = _r(s, 2)
        reach = 0.35 + 0.65 * _r(s, 3)                       # how much of the device this strike lights
        near = max(0.0, 1 - abs(x - origin) / reach)
        if near <= 0:
            continue
        jitter = 0.75 + 0.25 * _r(s, 4, int(x * 97))
        flash = _pulse(dt, 0.035)                             # the main bolt
        flick = 0.75 * _pulse(dt - (0.09 + 0.08 * _r(s, 5)), 0.03)       # a re-strike
        if _r(s, 6) > 0.5:
            flick = max(flick, 0.55 * _pulse(dt - (0.22 + 0.1 * _r(s, 7)), 0.03))
        glow = 0.35 * math.exp(-max(0.0, dt) / 0.28) if dt > 0 else 0.0
        peak = max(flash, flick)
        level = max(level, (max(peak, glow)) * near * jitter)
        white = max(white, peak * near)
    return min(1.0, level), min(1.0, white)


def starlight(t, speed, i):
    """Each light twinkles on its own: a soft rise and fall, with long dark gaps. Returns (level, colour pick)."""
    period = TWINKLE[max(0, min(4, speed))] * (0.75 + 0.5 * _r(i, 11))
    tt = t + _r(i, 12) * period
    cycle = int(tt // period)
    if _r(i, cycle, 13) > 0.5:                                 # this star stays dark this time round
        return SKY, 0
    ph = (tt % period) / period
    lit = 0.45                                                 # part of the cycle the star is visible
    level = math.sin(math.pi * ph / lit) ** 2 if ph < lit else 0.0
    return max(SKY, level), int(_r(i, cycle, 14) * 1000)


def frame(effect, t, speed, colors, n):
    """`n` LED colours for a soft effect. colors: (r, g, b) 0..255 (already for LEDs)."""
    out = []
    for i in range(n):
        x = i / max(1, n - 1)
        if effect == "lightning":
            level, white = lightning(t, speed, x)
            r, g, b = colors[0]
            out.append(tuple(min(255, int((c + (255 - c) * white * 0.8) * level)) for c in (r, g, b)))
        else:
            level, pick = starlight(t, speed, i)
            r, g, b = colors[pick % len(colors)]
            out.append((int(r * level), int(g * level), int(b * level)))
    return out
