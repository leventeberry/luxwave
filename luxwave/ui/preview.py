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


# Standard looks for effects several devices share (a device can swap in its own via Device.previews).
PATTERNS = {"runway", "tide", "stack", "neon", "tunnel", "staggered", "color_ring", "chase", "ticker",
            "fluctuation", "transmit"}
PRESETS = {"gradient", "color_transfer", "fade_out", "contest", "cross_over", "bullet_stack", "parallel",
           "shock_wave", "ripple", "drizzle", "endless", "shuttle_run", "river", "hourglass", "pioneer",
           "electric", "transform", "snooker", "ping_pong", "blow_up"}


def _preset(cr, w, h, tt, effect, cols, k):
    """Small animations: shared effect patterns and the Strimer's built-in effects, each matching its name."""
    import cairo
    n = len(cols)

    def col(i, a=1.0):
        r, g, b = cols[int(i) % n]
        cr.set_source_rgba(r * k, g * k, b * k, a)

    def bar(x0, x1, i, a=1.0, y0=0.0, y1=1.0):
        col(i, a)
        cr.rectangle(min(x0, x1) * w, y0 * h, abs(x1 - x0) * w, (y1 - y0) * h)
        cr.fill()

    def glow(x, i, width=0.12, a=1.0, y=0.5, rad=None):
        r, g, b = cols[int(i) % n]
        rad = rad or width * w
        grd = cairo.RadialGradient(x * w, y * h, 0, x * w, y * h, rad)
        grd.add_color_stop_rgba(0, r * k, g * k, b * k, a)
        grd.add_color_stop_rgba(1, r * k, g * k, b * k, 0)
        cr.set_source(grd)
        cr.paint()

    ph = tt % 1.0
    tri = 1 - abs(2 * ph - 1)                               # 0 -> 1 -> 0
    if effect == "gradient":                                 # a smooth multi-color ribbon sliding along
        g = cairo.LinearGradient(0, 0, w, 0)
        for i in range(7):
            r, gg, b = cols[i % n]
            g.add_color_stop_rgb(((i / 6 + tt * 0.2) % 1.0), r * k, gg * k, b * k)
        cr.set_source(g)
        cr.paint()
    elif effect == "color_transfer":                         # each block hands its color to the next
        for i in range(6):
            bar(i / 6, (i + 1) / 6 - 0.01, i + int(tt * 1.5))
    elif effect == "fade_out":                               # lights up, then fades away
        bar(0, 1, int(tt), (1 - ph) ** 2)
    elif effect == "contest":                                # two colors push against each other
        mid = 0.5 + 0.3 * math.sin(tt * 2.2)
        bar(0, mid, 0)
        bar(mid, 1, 3)
    elif effect == "cross_over":                             # two heads pass through each other
        glow(ph, 0, 0.18)
        glow(1 - ph, 3, 0.18)
    elif effect == "bullet_stack":                           # bullets fly in and stack up at the end
        stacked = int(tt * 1.2) % 6
        for i in range(stacked):
            bar(1 - (i + 1) / 8, 1 - i / 8 - 0.01, i)
        x = (tt * 1.2 % 1.0) * (1 - (stacked + 1) / 8)
        bar(x, x + 0.08, stacked)
    elif effect == "parallel":                               # several lanes moving side by side
        for lane in range(3):
            x = (tt * (0.5 + 0.2 * lane) + lane / 3) % 1.2 - 0.1
            bar(x, x + 0.25, lane * 2, 1.0, lane / 3 + 0.04, (lane + 1) / 3 - 0.04)
    elif effect == "shock_wave":                             # a pulse bursts out from the middle
        glow(0.5 - ph * 0.5, int(tt), 0.1, 1 - ph)
        glow(0.5 + ph * 0.5, int(tt), 0.1, 1 - ph)
    elif effect == "ripple":                                 # rings spreading from the centre, one after another
        for j in range(3):
            p = (tt * 0.8 + j / 3) % 1.0
            cr.set_line_width(h * 0.12)
            col(j * 2, 1 - p)
            cr.arc(w / 2, h / 2, p * w * 0.6, 0, 2 * math.pi)
            cr.stroke()
    elif effect == "drizzle":                                # drops falling at random spots
        random.seed(7)
        for j in range(12):
            x, speed, off = random.random(), 0.6 + random.random(), random.random()
            y = (tt * speed + off) % 1.2 - 0.1
            col(j, 0.9)
            cr.rectangle(x * w, y * h, max(2, w / 60), h * 0.25)
            cr.fill()
    elif effect == "endless":                                # segments chasing round in a loop
        for j in range(4):
            x = (tt * 0.4 + j / 4) % 1.0
            bar(x, x + 0.12, j)
    elif effect == "shuttle_run":                            # one light running back and forth
        glow(0.08 + 0.84 * tri, int(tt), 0.14)
    elif effect == "river":                                  # a gently flowing wave of color
        for x in range(0, int(w) + 4, 4):
            v = 0.5 + 0.5 * math.sin(x / w * 6 - tt * 3)
            col(x / w * 3 + tt, 0.35 + 0.65 * v)
            cr.rectangle(x, 0, 4, h)
            cr.fill()
    elif effect == "hourglass":                              # fills toward the middle, then drains
        f = tri * 0.5
        bar(0, f, 0)
        bar(1 - f, 1, 0)
    elif effect == "pioneer":                                # a leader that leaves a trail behind it
        x = ph
        bar(0, x, int(tt), 0.35)
        glow(x, int(tt), 0.08)
    elif effect == "electric":                               # flickering jagged current
        random.seed(int(tt * 10))
        cr.set_line_width(max(2, h / 12))
        col(int(tt * 3))
        cr.move_to(0, h / 2)
        for x in range(1, 9):
            cr.line_to(x / 8 * w, h * (0.2 + 0.6 * random.random()))
        cr.stroke()
    elif effect == "transform":                              # whole strip morphs from color to color
        r1, g1, b1 = cols[int(tt) % n]
        r2, g2, b2 = cols[(int(tt) + 1) % n]
        cr.set_source_rgb(k * (r1 + (r2 - r1) * ph), k * (g1 + (g2 - g1) * ph), k * (b1 + (b2 - b1) * ph))
        cr.paint()
    elif effect == "snooker":                                # balls roll, collide and bounce apart
        d = 0.45 * tri
        glow(0.5 - d - 0.05, 0, 0.09, y=0.5)
        glow(0.5 + d + 0.05, 3, 0.09, y=0.5)
    elif effect == "ping_pong":                              # a ball bouncing end to end, paddles at the ends
        bar(0, 0.03, 2)
        bar(0.97, 1, 4)
        glow(0.06 + 0.88 * tri, 0, 0.08)
    elif effect == "runway":                                 # landing lights racing along in sequence
        for j in range(8):
            a = max(0.0, 1 - ((ph * 8 - j) % 8) / 3)
            bar(j / 8 + 0.02, (j + 1) / 8 - 0.02, j // 4, a, 0.3, 0.7)
    elif effect == "tide":                                   # color washes in and back out
        level = 0.1 + 0.8 * (0.5 - 0.5 * math.cos(tt * 1.6))
        g = cairo.LinearGradient(0, 0, w, 0)
        r1, g1, b1 = cols[0]
        r2, g2, b2 = cols[1 % n]
        g.add_color_stop_rgb(0, r1 * k, g1 * k, b1 * k)
        g.add_color_stop_rgb(level, r2 * k, g2 * k, b2 * k)
        g.add_color_stop_rgba(min(1.0, level + 0.12), r2 * k, g2 * k, b2 * k, 0)
        cr.set_source(g)
        cr.paint()
    elif effect == "stack":                                  # blocks stack up one by one, then clear
        filled = int(tt * 2.5) % 10
        for j in range(filled):
            bar(j / 9 + 0.01, (j + 1) / 9 - 0.01, j // 3)
    elif effect == "neon":                                   # neon tubes buzzing on, one flickers
        random.seed(int(tt * 8))
        for j in range(4):
            on = j != int(tt) % 4 or random.random() > 0.5
            glow(j / 4 + 0.125, j, 0.2, 0.9 if on else 0.15)
            bar(j / 4 + 0.03, (j + 1) / 4 - 0.03, j, 1.0 if on else 0.2, 0.42, 0.58)
    elif effect == "tunnel":                                 # bands rushing outward from the middle
        for j in range(6):
            p = (tt * 0.6 + j / 6) % 1.0
            for x in (0.5 - p * 0.55, 0.5 + p * 0.55):
                bar(x - 0.025, x + 0.025, j, 1 - p * 0.6)
    elif effect == "staggered":                              # alternating blocks trade places
        flip = int(tt * 1.5) % 2
        for j in range(8):
            bar(j / 8 + 0.01, (j + 1) / 8 - 0.01, (j + flip) % 2)
    elif effect == "color_ring":                             # colored segments circling round
        for j in range(6):
            x = (j / 6 + tt * 0.25) % 1.0
            bar(x, x + 1 / 6 - 0.01, j)
            if x + 1 / 6 > 1:
                bar(x - 1, x - 5 / 6 - 0.01, j)
    elif effect == "chase":                                  # theater chase: every third light, marching
        step = int(tt * 6)
        for j in range(15):
            if (j + step) % 3 == 0:
                glow((j + 0.5) / 15, step // 3, 0.04)
    elif effect == "ticker":                                 # ticker tape scrolling past
        for j in range(12):
            x = (j / 12 - tt * 0.3) % 1.0
            bar(x, x + (0.05 if j % 3 else 0.025), j // 4, 1.0, 0.38, 0.62)
    elif effect == "fluctuation":                            # brightness rippling along the strip
        for x in range(0, int(w) + 3, 3):
            v = 0.5 + 0.5 * math.sin(x / w * 9 + tt * 4) * math.sin(tt * 1.3 + x / w * 3)
            col(0, 0.15 + 0.85 * v)
            cr.rectangle(x, 0, 3, h)
            cr.fill()
    elif effect == "transmit":                               # packets sent one after another
        for j in range(3):
            x = (ph + j / 3) % 1.0
            bar(x, x + 0.1, int(tt) + j, 1 - x * 0.5, 0.25, 0.75)
    elif effect == "blow_up":                                # grows from the middle, then bursts
        if ph < 0.75:
            f = ph / 0.75 * 0.5
            bar(0.5 - f, 0.5 + f, int(tt))
        else:
            bar(0, 1, int(tt), (1 - ph) * 4)


def draw(cr, w, h, t, effect, colors, speed=2, brightness=100, radius=14):
    """colors: list of (r, g, b) 0-255."""
    import cairo
    # colors=None: the effect has its own built-in colors (e.g. Strimer presets) -> show a rainbow palette
    cols = ([_hsv(i / 6) for i in range(6)] if colors is None
            else [(r / 255, g / 255, b / 255) for r, g, b in (colors or [(160, 0, 255)])])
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
    elif effect == "rainbow":
        fill_gradient([(i / 8, _hsv(i / 8 - tt * 0.25)) for i in range(9)])
    elif effect == "spectrum":
        r, g, b = _hsv(tt * 0.12)
        cr.set_source_rgb(r * k, g * k, b * k)
        cr.paint()
    elif effect == "fire":
        random.seed(int(tt * 12))
        fill_gradient([(i / 10, (1.0, 0.25 + 0.35 * random.random(), 0.0)) for i in range(11)])
    elif effect in ("starlight", "starry"):
        from ..soft_effects import starlight
        if effect == "starry":                               # one color, like a still night sky
            cols = cols[:1]
        rad = max(2, h / 12)
        for i in range(16):                                  # same twinkle timing as the real LEDs
            level, pick = starlight(t, speed, i)
            x, y = (0.05 + 0.9 * ((i * 0.618) % 1)) * w, (0.15 + 0.7 * ((i * 0.377 + 0.2) % 1)) * h
            r, g, b = cols[pick % len(cols)]
            cr.set_source_rgba(r * k, g * k, b * k, level)
            cr.arc(x, y, rad, 0, 2 * math.pi)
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
        from ..soft_effects import lightning
        r, g, b = cols[0]
        n = 24                                               # same strikes as the real LEDs
        for i in range(n):
            level, white = lightning(t, speed, i / (n - 1))
            cr.set_source_rgb(*((c + (1 - c) * white * 0.8) * level * k for c in (r, g, b)))
            cr.rectangle(w * i / n, 0, w / n + 1, h)
            cr.fill()
    elif effect in PRESETS or effect in PATTERNS:
        _preset(cr, w, h, tt, effect, cols, k)
    elif effect == "mixing":
        if len(cols) == 1:                                  # blend toward a darker, shifted shade
            r, g, b = cols[0]
            cols = [cols[0], (b * 0.6, r * 0.6, g * 0.9)]
        n = len(cols)
        stops = []
        for i in range(n + 1):
            c = cols[i % n]
            stops.append(((i / n + tt * 0.15) % 1.0, c))
        stops.sort()
        fill_gradient([(0, cols[0])] + stops + [(1, cols[-1])])
    else:  # meteor (and anything new): a bright head with a fading tail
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
