"""Animated effect previews drawn with cairo (used for the hero banner and effect tiles)."""
import colorsys
import math
import random


def _hsv(h, s=1.0, v=1.0):
    return colorsys.hsv_to_rgb(h % 1.0, s, v)


def _rounded(cr, w, h, r):
    cr.new_sub_path()
    cr.arc(w - r, r, r, -math.pi / 2, 0)
    cr.arc(w - r, h - r, r, 0, math.pi / 2)
    cr.arc(r, h - r, r, math.pi / 2, math.pi)
    cr.arc(r, r, r, math.pi, 3 * math.pi / 2)
    cr.close_path()


def draw(cr, w, h, t, effect, colors, speed=2, brightness=100, radius=14):
    """colors: list of (r, g, b) 0-255."""
    import cairo
    cols = [(r / 255, g / 255, b / 255) for r, g, b in (colors or [(160, 0, 255)])]
    k = max(brightness, 8) / 100
    v = 0.35 + 0.25 * speed           # animation speed factor
    tt = t * v

    _rounded(cr, w, h, radius)
    cr.clip()
    cr.set_source_rgb(0.05, 0.05, 0.07)
    cr.paint()

    def fill_gradient(stops):
        g = cairo.LinearGradient(0, 0, w, 0)
        for pos, (r, gg, b) in stops:
            g.add_color_stop_rgb(pos, r * k, gg * k, b * k)
        cr.set_source(g)
        cr.paint()

    if effect == "off":
        pass
    elif effect == "static":
        r, g, b = cols[0]
        cr.set_source_rgb(r * k, g * k, b * k)
        cr.paint()
    elif effect == "breathing":
        from ..drivers.base import BREATH_PERIOD
        period = BREATH_PERIOD[max(0, min(4, speed))]   # same timing as the real LEDs
        ph = (t % period) / period
        a = 0.06 + 0.94 * (1 - math.cos(2 * math.pi * ph)) / 2
        r, g, b = cols[int(t / period) % len(cols)]
        cr.set_source_rgb(r * k * a, g * k * a, b * k * a)
        cr.paint()
    elif effect in ("rainbow", "neon", "tunnel", "staggered", "color_ring"):
        fill_gradient([(i / 8, _hsv(i / 8 - tt * 0.25)) for i in range(9)])
    elif effect == "spectrum":
        r, g, b = _hsv(tt * 0.12)
        cr.set_source_rgb(r * k, g * k, b * k)
        cr.paint()
    elif effect == "fire":
        random.seed(int(tt * 12))
        fill_gradient([(i / 10, (1.0, 0.25 + 0.35 * random.random(), 0.0)) for i in range(11)])
    elif effect in ("starlight", "starry"):
        random.seed(int(tt * 3))
        for _ in range(14):
            x, y = random.random() * w, random.random() * h
            r, g, b = cols[random.randrange(len(cols))]
            a = 0.5 + 0.5 * math.sin(tt * 3 + x)
            cr.set_source_rgba(r * k, g * k, b * k, a)
            cr.arc(x, y, max(2, h / 14), 0, 2 * math.pi)
            cr.fill()
    elif effect == "reactive":
        r, g, b = cols[0]
        ph = (tt * 0.7) % 1.0
        grad = cairo.RadialGradient(w * 0.5, h * 0.5, 0, w * 0.5, h * 0.5, max(w, h) * ph)
        grad.add_color_stop_rgba(0, r * k, g * k, b * k, 0)
        grad.add_color_stop_rgba(0.85, r * k, g * k, b * k, 1 - ph)
        grad.add_color_stop_rgba(1, r * k, g * k, b * k, 0)
        cr.set_source(grad)
        cr.paint()
    elif effect == "lightning":
        random.seed(int(tt * 6))
        if random.random() > 0.65:
            r, g, b = cols[0]
            cr.set_source_rgb(r * k, g * k, b * k)
            cr.paint()
    elif effect in ("mixing", "tide"):
        n = len(cols)
        stops = []
        for i in range(n + 1):
            c = cols[i % n]
            stops.append(((i / n + tt * 0.15) % 1.0, c))
        stops.sort()
        fill_gradient([(0, cols[0])] + stops + [(1, cols[-1])])
    else:  # meteor, runway, stack and friends: a bright head with a fading tail
        pos = (tt * 0.35) % 1.3 - 0.15
        r, g, b = cols[int(tt * 0.35) % len(cols)]
        grad = cairo.LinearGradient(0, 0, w, 0)
        grad.add_color_stop_rgba(max(0, pos - 0.35), r * k, g * k, b * k, 0)
        grad.add_color_stop_rgba(max(0, min(1, pos)), r * k, g * k, b * k, 1)
        grad.add_color_stop_rgba(max(0, min(1, pos + 0.02)), 0, 0, 0, 0)
        cr.set_source(grad)
        cr.paint()

    # soft sheen so it reads as light, not a flat swatch
    sheen = cairo.LinearGradient(0, 0, 0, h)
    sheen.add_color_stop_rgba(0, 1, 1, 1, 0.10)
    sheen.add_color_stop_rgba(0.5, 1, 1, 1, 0.0)
    sheen.add_color_stop_rgba(1, 0, 0, 0, 0.25)
    cr.set_source(sheen)
    cr.paint()
