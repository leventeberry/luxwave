"""Custom-drawn pieces of the LuxWave "console" look: backdrop, node graph, chips.

Everything here is drawn with cairo/Pango so it looks the same everywhere and can animate.
"""
import math
import os
import time

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Pango", "1.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Gtk, Pango, PangoCairo  # noqa: E402

SANS, MONO = "Space Grotesk", "JetBrains Mono"
_FONTS = os.path.join(os.path.dirname(os.path.dirname(__file__)), "themes", "builtin", "core", "assets")


def load_fonts():
    """Make the UI fonts available (they ship with the Core theme, so nothing is duplicated)."""
    from ..themes import _load_font
    for f in ("SpaceGrotesk.ttf", "JetBrainsMono.ttf"):
        path = os.path.join(_FONTS, f)
        if os.path.exists(path):
            _load_font(path)


def text(cr, s, x, y, size, family=SANS, weight=Pango.Weight.NORMAL, rgba=(1, 1, 1, 1), align=0.0,
         spacing=0.0, max_w=None):
    """Draw text with Pango at (x, y) = top-left (align 0), centre (0.5) or right (1). Returns (w, h)."""
    layout = PangoCairo.create_layout(cr)
    fd = Pango.FontDescription()
    fd.set_family(family)
    fd.set_absolute_size(size * Pango.SCALE)
    fd.set_weight(weight)
    layout.set_font_description(fd)
    if spacing:
        attrs = Pango.AttrList()
        attrs.insert(Pango.attr_letter_spacing_new(int(spacing * Pango.SCALE)))
        layout.set_attributes(attrs)
    if max_w:
        layout.set_width(int(max_w * Pango.SCALE))
        layout.set_ellipsize(Pango.EllipsizeMode.END)
    layout.set_text(s, -1)
    w, h = layout.get_pixel_size()
    cr.set_source_rgba(*rgba)
    cr.move_to(x - w * align, y)
    PangoCairo.show_layout(cr, layout)
    return w, h


def rounded(cr, x, y, w, h, r):
    r = min(r, w / 2, h / 2)
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    cr.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
    cr.close_path()


class Animated(Gtk.DrawingArea):
    """A drawing area that redraws on every frame while it's on screen."""

    def __init__(self, **kw):
        super().__init__(**kw)
        self.set_draw_func(self._draw_frame)
        self.add_tick_callback(lambda *_: (self.queue_draw(), True)[1])

    def _draw_frame(self, _a, cr, w, h):
        self.draw(cr, w, h, time.monotonic())

    def draw(self, cr, w, h, t):
        pass


class Backdrop(Animated):
    """Near-black with a faint dot grid and a soft glow in the accent color that drifts slowly."""

    def __init__(self, accent=(0.62, 0.3, 1.0)):
        super().__init__(hexpand=True, vexpand=True, can_target=False)
        self.accent = accent
        self.glow = (0.62, 0.42)

    def draw(self, cr, w, h, t):
        import cairo
        cr.set_source_rgb(0.024, 0.027, 0.039)
        cr.paint()
        r, g, b = self.accent
        gx = w * self.glow[0] + math.cos(t * 0.11) * w * 0.05
        gy = h * self.glow[1] + math.sin(t * 0.09) * h * 0.05
        rad = max(w, h) * 0.42
        grad = cairo.RadialGradient(gx, gy, 0, gx, gy, rad)
        grad.add_color_stop_rgba(0, r, g, b, 0.20)
        grad.add_color_stop_rgba(0.5, r, g, b, 0.06)
        grad.add_color_stop_rgba(1, r, g, b, 0)
        cr.set_source(grad)
        cr.paint()
        step = 28
        cx, cy = w * 0.6, h * 0.45
        for y in range(step // 2, int(h), step):
            for x in range(step // 2, int(w), step):
                d = math.hypot((x - cx) / w, (y - cy) / h)
                a = max(0.0, 0.075 * (1 - d * 1.6))
                if a > 0.005:
                    cr.set_source_rgba(1, 1, 1, a)
                    cr.rectangle(x, y, 1.4, 1.4)
                    cr.fill()


class NodeGraph(Animated):
    """Your PC in the middle, every device as a card, joined by glowing lines with light pulses.

    nodes: list of dicts {id, title, sub, colors: [(r,g,b)…] or None (= rainbow)}; on_pick(id) when clicked."""

    CARD_W, CARD_H = 196, 62

    def __init__(self, on_pick, accent=(0.62, 0.3, 1.0)):
        super().__init__(hexpand=True, vexpand=True)
        self.set_size_request(-1, 500)
        self.on_pick, self.accent = on_pick, accent
        self.nodes, self.core = [], {"title": "Your PC", "sub": ""}
        self.hover, self._boxes = None, {}
        motion = Gtk.EventControllerMotion()
        motion.connect("motion", lambda _c, x, y: self._set_hover(self._hit(x, y)))
        motion.connect("leave", lambda *_: self._set_hover(None))
        self.add_controller(motion)
        click = Gtk.GestureClick()
        click.connect("released", lambda _g, _n, x, y: (h := self._hit(x, y)) and self.on_pick(h))
        self.add_controller(click)

    def _set_hover(self, key):
        self.hover = key
        self.set_cursor_from_name("pointer" if key else None)

    def _hit(self, x, y):
        for key, (bx, by, bw, bh) in self._boxes.items():
            if bx <= x <= bx + bw and by <= y <= by + bh:
                return key
        return None

    def _layout(self, w, h):
        cw, ch = self.CARD_W, self.CARD_H
        core = (w / 2 - 110, h / 2 - 78, 220, 156)
        left = self.nodes[: (len(self.nodes) + 1) // 2]
        right = self.nodes[len(left):]
        boxes = {"__core__": core}
        for side, group in ((0, left), (1, right)):
            n = max(1, len(group))
            span = min(h - ch - 20, n * (ch + 46))
            for i, nd in enumerate(group):
                y = h / 2 - span / 2 + (span - ch) * (i / (n - 1) if n > 1 else 0.5)
                gap = max(70, min(220, (w - 220) / 2 - cw - 24))       # room between the PC and the cards
                x = core[0] - gap - cw if side == 0 else core[0] + core[2] + gap
                boxes[nd["id"]] = (x, y, cw, ch)
        return boxes

    def draw(self, cr, w, h, t):
        import cairo
        self._boxes = boxes = self._layout(w, h)
        ar, ag, ab = self.accent
        cx, cy, cw, chh = boxes["__core__"]
        # connections
        for k, nd in enumerate(self.nodes):
            x, y, bw, bh = boxes[nd["id"]]
            left = x < cx
            sx, sy = (cx, cy + chh * (0.3 + 0.4 * (k % 3) / 2)) if left else (cx + cw, cy + chh * (0.3 + 0.4 * (k % 3) / 2))
            ex, ey = (x + bw, y + bh / 2) if left else (x, y + bh / 2)
            mx = (sx + ex) / 2
            hot = self.hover == nd["id"]
            col = nd["colors"][0] if nd.get("colors") else (ar, ag, ab)
            grad = cairo.LinearGradient(sx, sy, ex, ey)
            grad.add_color_stop_rgba(0, ar, ag, ab, 0.95 if hot else 0.75)
            grad.add_color_stop_rgba(1, *col, 0.9 if hot else 0.35)
            cr.set_source(grad)
            cr.set_line_width(2.4 if hot else 1.4)
            cr.move_to(sx, sy)
            cr.curve_to(mx, sy, mx, ey, ex, ey)
            cr.stroke()
            # a pulse of light travelling out to the device
            p = (t * 0.32 + k * 0.17) % 1.0
            q = 1 - p
            px = q ** 3 * sx + 3 * q * q * p * mx + 3 * q * p * p * mx + p ** 3 * ex
            py = q ** 3 * sy + 3 * q * q * p * sy + 3 * q * p * p * ey + p ** 3 * ey
            glow = cairo.RadialGradient(px, py, 0, px, py, 9)
            glow.add_color_stop_rgba(0, 1, 1, 1, 0.95 * math.sin(p * math.pi))
            glow.add_color_stop_rgba(0.35, *col, 0.6 * math.sin(p * math.pi))
            glow.add_color_stop_rgba(1, *col, 0)
            cr.set_source(glow)
            cr.arc(px, py, 9, 0, 2 * math.pi)
            cr.fill()
        # the PC in the middle
        halo = cairo.RadialGradient(cx + cw / 2, cy + chh / 2, 10, cx + cw / 2, cy + chh / 2, cw)
        halo.add_color_stop_rgba(0, ar, ag, ab, 0.28)
        halo.add_color_stop_rgba(1, ar, ag, ab, 0)
        cr.set_source(halo)
        cr.paint()
        rounded(cr, cx, cy, cw, chh, 22)
        fill = cairo.LinearGradient(0, cy, 0, cy + chh)
        fill.add_color_stop_rgba(0, ar * 0.35, ag * 0.35, ab * 0.35, 0.95)
        fill.add_color_stop_rgba(1, 0.05, 0.055, 0.075, 0.97)
        cr.set_source(fill)
        cr.fill_preserve()
        cr.set_source_rgba(ar, ag, ab, 0.7)
        cr.set_line_width(1.2)
        cr.stroke()
        text(cr, "YOUR PC", cx + 20, cy + 20, 11, MONO, rgba=(ar * 0.6 + 0.4, ag * 0.6 + 0.4, ab * 0.6 + 0.4, 1), spacing=1.5)
        text(cr, self.core["title"], cx + 20, cy + 40, 24, SANS, Pango.Weight.BOLD, max_w=cw - 40)
        text(cr, self.core["sub"], cx + 20, cy + 82, 11, MONO, rgba=(0.6, 0.63, 0.7, 1), max_w=cw - 40)
        if self.core.get("live"):
            text(cr, self.core["live"], cx + 20, cy + 112, 12, MONO, Pango.Weight.SEMIBOLD,
                 rgba=(0.49, 1.0, 0.54, 0.95), max_w=cw - 40)
        # device cards
        for nd in self.nodes:
            x, y, bw, bh = boxes[nd["id"]]
            hot = self.hover == nd["id"]
            if hot:
                y -= 2
            rounded(cr, x, y, bw, bh, 14)
            cr.set_source_rgba(0.075, 0.08, 0.11, 0.96 if hot else 0.92)
            cr.fill_preserve()
            cr.set_source_rgba(ar, ag, ab, 0.8) if hot else cr.set_source_rgba(1, 1, 1, 0.09)
            cr.set_line_width(1.2)
            cr.stroke()
            sw = 13
            if nd.get("colors"):
                cr.set_source_rgb(*nd["colors"][0])
            else:
                rb = cairo.LinearGradient(x + 16, 0, x + 16 + sw, 0)
                for i in range(7):
                    rb.add_color_stop_rgb(i / 6, *_hsv(i / 6))
                cr.set_source(rb)
            rounded(cr, x + 16, y + 17, sw, sw, 4)
            cr.fill()
            text(cr, nd["title"], x + 38, y + 12, 14, SANS, Pango.Weight.SEMIBOLD, max_w=bw - 50)
            text(cr, nd["sub"], x + 16, y + 37, 11, MONO, rgba=(0.55, 0.58, 0.66, 1), max_w=bw - 30)


def _hsv(h):
    import colorsys
    return colorsys.hsv_to_rgb(h % 1.0, 1, 1)


def chip(label, dot=None, css=()):
    """A small rounded status pill. dot: "ok" | "warn" | "accent" | None."""
    box = Gtk.Box(spacing=7, css_classes=["chip", *css], valign=Gtk.Align.CENTER)
    if dot:
        box.append(Gtk.Box(css_classes=["chip-dot", dot], valign=Gtk.Align.CENTER))
    lab = Gtk.Label(use_markup=True)
    lab.set_markup(label)
    box.append(lab)
    box.label = lab
    return box
