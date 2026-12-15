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
    WIDE = 760          # below this the cards go in a grid under the PC

    def __init__(self, on_pick, accent=(0.62, 0.3, 1.0)):
        super().__init__(hexpand=True, vexpand=True)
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

    def do_get_request_mode(self):
        return Gtk.SizeRequestMode.HEIGHT_FOR_WIDTH

    def do_measure(self, orientation, for_size):
        if orientation == Gtk.Orientation.HORIZONTAL:
            return 240, self.WIDE, -1, -1
        h = 500 if for_size < 0 or for_size >= self.WIDE else self._grid(for_size)[1]
        return h, h, -1, -1

    def _grid(self, w):
        """Narrow window: the PC on top, cards in rows below. Returns (boxes, height)."""
        gap, ch, top = 14, self.CARD_H, 156 + 44
        cols = max(1, int((w + gap) // (self.CARD_W + gap)))
        cw = min(300, (w - gap * (cols - 1)) / cols)
        x0 = (w - cols * cw - (cols - 1) * gap) / 2
        boxes = {"__core__": (w / 2 - 110, 8, 220, 156)}
        for i, nd in enumerate(self.nodes):
            boxes[nd["id"]] = (x0 + (i % cols) * (cw + gap), top + (i // cols) * (ch + gap), cw, ch)
        return boxes, top + -(-len(self.nodes) // cols) * (ch + gap)

    def _layout(self, w, h):
        if w < self.WIDE:
            return self._grid(w)[0]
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
            if w < self.WIDE:                        # cards below the PC: come in from above
                sx, sy, ex, ey = cx + cw / 2, cy + chh, x + bw / 2, y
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


class CurveEditor(Animated):
    """Temperature (x) vs speed (y) grid with a draggable curve, like L-Connect's.

    set(points, editable, floor, live=(temp, duty) or None, fixed=None). on_change(points) when the user edits;
    on_edit_preset(points) when they start dragging a preset (it becomes their own curve)."""

    T0, T1 = 20, 100
    PAD_L, PAD_R, PAD_T, PAD_B = 48, 16, 14, 30

    def __init__(self, on_change, accent=(0.62, 0.3, 1.0)):
        super().__init__(hexpand=True, vexpand=True)
        self.set_size_request(-1, 360)
        self.on_change, self.accent = on_change, accent
        self.points, self.editable, self.floor, self.live, self.fixed, self.disabled = [], True, 25, None, None, False
        self.emergency = 90
        self._drag = None
        drag = Gtk.GestureDrag()
        drag.connect("drag-begin", self._begin)
        drag.connect("drag-update", self._update)
        drag.connect("drag-end", self._end)
        self.add_controller(drag)
        click = Gtk.GestureClick()
        click.connect("pressed", self._pressed)
        self.add_controller(click)

    # geometry
    def _plot(self):
        w, h = self.get_width(), self.get_height()
        return self.PAD_L, self.PAD_T, w - self.PAD_L - self.PAD_R, h - self.PAD_T - self.PAD_B

    def _xy(self, t, d):
        x, y, pw, ph = self._plot()
        return x + (t - self.T0) / (self.T1 - self.T0) * pw, y + (1 - d / 100) * ph

    def _td(self, px, py):
        x, y, pw, ph = self._plot()
        t = self.T0 + (px - x) / pw * (self.T1 - self.T0)
        d = (1 - (py - y) / ph) * 100
        return t, d

    def _near(self, px, py):
        for i, (t, d) in enumerate(self.points):
            x, y = self._xy(t, d)
            if math.hypot(px - x, py - y) < 14:
                return i
        return None

    # interaction
    def _pressed(self, _g, n, px, py):
        if self.disabled or n != 2:
            return
        i = self._near(px, py)
        if self.fixed is not None:
            return
        pts = list(self.points)
        if i is not None and len(pts) > 2:
            pts.pop(i)
        elif i is None:
            t, d = self._td(px, py)
            pts.append((round(min(self.T1, max(self.T0, t))), round(min(100, max(self.floor, d)))))
            pts.sort()
        else:
            return
        self.points = pts
        self.on_change(self._export())

    def _begin(self, _g, px, py):
        self._drag = None
        if self.disabled:
            return
        if self.fixed is not None:
            self._drag = ("fixed", py)
            return
        i = self._near(px, py)
        if i is not None:
            self._drag = ("point", i, px, py)

    def _update(self, _g, dx, dy):
        if not self._drag:
            return
        if self._drag[0] == "fixed":
            _t, d = self._td(0, self._drag[1] + dy)
            self.fixed = round(min(100, max(self.floor, d)))
            return
        _k, i, px, py = self._drag
        t, d = self._td(px + dx, py + dy)
        lo = self.points[i - 1][0] + 1 if i > 0 else self.T0
        hi = self.points[i + 1][0] - 1 if i + 1 < len(self.points) else self.T1
        self.points[i] = (round(min(hi, max(lo, t))), round(min(100, max(self.floor, d))))

    def _end(self, *_):
        if self._drag:
            self.on_change(self._export())
        self._drag = None

    def _export(self):
        return {"duty": self.fixed} if self.fixed is not None else {"points": [list(p) for p in self.points]}

    # drawing
    def draw(self, cr, w, h, t):
        import cairo
        x0, y0, pw, ph = self._plot()
        ar, ag, ab = self.accent
        # grid + labels
        cr.set_line_width(1)
        for k in range(11):
            yy = y0 + ph * k / 10
            cr.set_source_rgba(1, 1, 1, 0.05)
            cr.move_to(x0, yy)
            cr.line_to(x0 + pw, yy)
            cr.stroke()
            text(cr, f"{100 - k * 10}%", x0 - 8, yy - 7, 10, MONO, rgba=(0.36, 0.38, 0.45, 1), align=1)
        for k in range(11):
            tt = self.T0 + k * 8
            xx = x0 + pw * k / 10
            cr.set_source_rgba(1, 1, 1, 0.05)
            cr.move_to(xx, y0)
            cr.line_to(xx, y0 + ph)
            cr.stroke()
            text(cr, f"{tt}°", xx, y0 + ph + 8, 10, MONO, rgba=(0.36, 0.38, 0.45, 1), align=0.5)
        # floor band and emergency line
        fy = self._xy(0, self.floor)[1]
        cr.set_source_rgba(1, 0.3, 0.35, 0.06)
        cr.rectangle(x0, fy, pw, y0 + ph - fy)
        cr.fill()
        text(cr, f"floor {self.floor}%", x0 + 8, fy + 4, 10, MONO, rgba=(1, 0.5, 0.55, 0.7))
        ex = self._xy(self.emergency, 0)[0]
        cr.set_source_rgba(1, 0.3, 0.35, 0.55)
        cr.set_dash([3, 4])
        cr.move_to(ex, y0)
        cr.line_to(ex, y0 + ph)
        cr.stroke()
        cr.set_dash([])
        text(cr, "100% above", ex - 6, y0 + 4, 10, MONO, rgba=(1, 0.5, 0.55, 0.8), align=1)
        if self.disabled:
            text(cr, "Your motherboard controls this", x0 + pw / 2, y0 + ph / 2 - 12, 18, SANS,
                 Pango.Weight.SEMIBOLD, rgba=(0.6, 0.63, 0.7, 0.9), align=0.5)
            text(cr, "pick a curve above to take over", x0 + pw / 2, y0 + ph / 2 + 14, 12, MONO,
                 rgba=(0.45, 0.48, 0.55, 0.9), align=0.5)
            return
        # the curve
        pts = [(self.T0, self.fixed), (self.T1, self.fixed)] if self.fixed is not None else self.points
        if not pts:
            return
        full = [(self.T0, pts[0][1])] + list(pts) + [(self.T1, pts[-1][1])]
        cr.move_to(*self._xy(*full[0]))
        for p in full[1:]:
            cr.line_to(*self._xy(*p))
        path = cr.copy_path()
        cr.line_to(*self._xy(self.T1, 0))
        cr.line_to(*self._xy(self.T0, 0))
        cr.close_path()
        fill = cairo.LinearGradient(0, y0, 0, y0 + ph)
        fill.add_color_stop_rgba(0, ar, ag, ab, 0.35)
        fill.add_color_stop_rgba(1, ar, ag, ab, 0.02)
        cr.set_source(fill)
        cr.fill()
        for width, alpha in ((9, 0.12), (5, 0.25), (2.5, 1.0)):     # soft glow, then the line
            cr.new_path()
            cr.append_path(path)
            cr.set_source_rgba(min(1, ar + 0.25), min(1, ag + 0.25), min(1, ab + 0.1), alpha)
            cr.set_line_width(width)
            cr.set_line_join(1)
            cr.stroke()
        if self.fixed is None:
            for i, p in enumerate(pts):
                x, y = self._xy(*p)
                active = self._drag and self._drag[0] == "point" and self._drag[1] == i
                cr.arc(x, y, 9 if active else 7, 0, 2 * math.pi)
                cr.set_source_rgb(*(self.accent if active else (0.024, 0.027, 0.039)))
                cr.fill_preserve()
                cr.set_source_rgb(0.86, 0.75, 1.0)
                cr.set_line_width(2.4)
                cr.stroke()
                if active:
                    text(cr, f"{p[0]:.0f}°C → {p[1]:.0f}%", x + 14, y - 28, 12, MONO, rgba=(1, 1, 1, 1))
        else:
            x, y = self._xy(self.T0 + (self.T1 - self.T0) / 2, self.fixed)
            text(cr, f"fixed {self.fixed}% — drag up or down", x, y - 28, 12, MONO, rgba=(1, 1, 1, 0.9), align=0.5)
        # where we are right now
        if self.live and self.live[0] is not None:
            temp, duty = self.live
            lx = self._xy(min(self.T1, max(self.T0, temp)), 0)[0]
            cr.set_source_rgba(0.49, 1.0, 0.54, 0.8)
            cr.set_dash([4, 5])
            cr.move_to(lx, y0)
            cr.line_to(lx, y0 + ph)
            cr.stroke()
            cr.set_dash([])
            if duty is not None:
                ly = self._xy(0, duty)[1]
                pulse = 6 + 2 * math.sin(t * 4)
                cr.arc(lx, ly, pulse, 0, 2 * math.pi)
                cr.set_source_rgba(0.49, 1.0, 0.54, 0.95)
                cr.fill()
            label = f"now {temp:.0f}°" + (f" · {duty:.0f}%" if duty is not None else "")
            text(cr, label, lx + 10, y0 + ph - 24, 11, MONO, Pango.Weight.SEMIBOLD, rgba=(0.49, 1.0, 0.54, 1))


class RpmGauge(Animated):
    """A 270° arc showing live RPM (and duty), with an eased needle."""

    def __init__(self, maximum=2200, accent=(0.62, 0.3, 1.0)):
        super().__init__()
        self.set_size_request(240, 210)
        self.maximum, self.accent, self.rpm, self.duty, self._shown = maximum, accent, None, None, 0.0
        self.caption = "RPM"

    def draw(self, cr, w, h, t):
        cx, cy, r = w / 2, h / 2 + 8, min(w, h) / 2 - 18
        start, sweep = math.radians(135), math.radians(270)
        target = 0.0 if not self.rpm else min(1.0, self.rpm / self.maximum)
        self._shown += (target - self._shown) * 0.08
        cr.set_line_cap(1)
        cr.set_line_width(14)
        cr.set_source_rgba(1, 1, 1, 0.06)
        cr.arc(cx, cy, r, start, start + sweep)
        cr.stroke()
        if self._shown > 0.005:
            ar, ag, ab = self.accent
            for width, alpha in ((24, 0.12), (14, 1.0)):
                cr.set_line_width(width)
                cr.set_source_rgba(ar, ag, ab, alpha)
                cr.arc(cx, cy, r, start, start + sweep * self._shown)
                cr.stroke()
        val = "—" if self.rpm is None else f"{self.rpm:,}"
        text(cr, val, cx, cy - 30, 44, SANS, Pango.Weight.BOLD, align=0.5)
        sub = self.caption + (f" · {self.duty}%" if self.duty is not None else "")
        text(cr, sub, cx, cy + 22, 12, MONO, rgba=(0.49, 0.52, 0.59, 1), align=0.5)


def led_color(effect, colors, speed, t, pos):
    """Color of one LED at position pos (0..1) along a device, time t — for the live device drawings."""
    import colorsys
    cols = [tuple(c / 255 for c in rgb) for rgb in (colors or [(160, 0, 255)])]
    v = 0.35 + 0.25 * speed
    if effect == "off":
        return (0.06, 0.065, 0.08)
    if effect in ("rainbow", "neon", "tunnel", "color_ring"):
        return colorsys.hsv_to_rgb((pos - t * v * 0.25) % 1, 1, 1)
    if effect in ("spectrum", "transform"):
        return colorsys.hsv_to_rgb((t * v * 0.12) % 1, 1, 1)
    if effect == "breathing":
        k = 0.08 + 0.92 * (1 - math.cos(t * v * 1.4)) / 2
        r, g, b = cols[int(t * v * 0.22) % len(cols)]
        return (r * k, g * k, b * k)
    if effect in ("static", "starry"):
        r, g, b = cols[int(pos * len(cols) * 0.999)] if len(cols) > 1 else cols[0]
        if effect == "starry":
            k = 0.4 + 0.6 * max(0.0, math.sin(t * 2.3 + pos * 37.0))
            return (r * k, g * k, b * k)
        return (r, g, b)
    # moving effects: a bright head travelling along with a fading tail
    head = (t * v * 0.45) % 1.0
    d = (head - pos) % 1.0
    k = max(0.06, 1 - d * 3.2)
    r, g, b = cols[int(t * v * 0.45) % len(cols)]
    return (r * k, g * k, b * k)


class DeviceHero(Animated):
    """A live drawing of the device in its current look. getter() -> (effect, colors_rgb255, speed)."""

    def __init__(self, kind, getter, count=None):
        super().__init__(hexpand=True)
        self.kind, self.getter, self.count = kind, getter, count or [3, 3]
        self.full = False                           # True: use the whole width (title and stats aren't beside it)

    def draw(self, cr, w, h, t):
        effect, colors, speed = self.getter()
        f = lambda pos: led_color(effect, colors, speed, t, pos)  # noqa: E731
        x0, rw = (w * 0.08, w * 0.84) if self.full else (w * 0.40, w * 0.40)   # between title and stats
        cr.save()
        cr.translate(x0, 0)
        getattr(self, f"_{self.kind}", self._bar)(cr, rw, h, f)
        cr.restore()

    @staticmethod
    def _glow(cr, x, y, r, rgb, a=0.55):
        import cairo
        g = cairo.RadialGradient(x, y, 0, x, y, r)
        g.add_color_stop_rgba(0, *rgb, a)
        g.add_color_stop_rgba(1, *rgb, 0)
        cr.set_source(g)
        cr.arc(x, y, r, 0, 2 * math.pi)
        cr.fill()

    def _fans(self, cr, w, h, f):
        rows = [n for n in self.count if n] or [3]
        size = min(100, (h - 30) / len(rows) - 14, (w - 40) / max(rows) - 18)
        total = 0
        for row, n in enumerate(rows):
            y = h / 2 + (row - (len(rows) - 1) / 2) * (size + 16)
            for i in range(n):
                x = w * 0.5 + (i - (n - 1) / 2) * (size + 18)
                c = f((total + i) / max(1, sum(rows)))
                self._glow(cr, x, y, size * 0.85, c, 0.4)
                for rr, lw in ((size * 0.46, size * 0.12), (size * 0.25, size * 0.05)):
                    for k in range(24):                      # each ring is made of LEDs
                        a0 = k / 24 * 2 * math.pi
                        cr.set_source_rgb(*f(((total + i) + k / 24) / max(1, sum(rows))))
                        cr.set_line_width(lw)
                        cr.arc(x, y, rr, a0, a0 + 2 * math.pi / 24 + 0.02)
                        cr.stroke()
                cr.set_source_rgb(0.03, 0.035, 0.05)
                cr.arc(x, y, size * 0.17, 0, 2 * math.pi)
                cr.fill()
            text(cr, f"PORT {row + 1}", w * 0.5 - (n / 2) * (size + 18) - 20, y - 7, 10, MONO,
                 rgba=(0.36, 0.38, 0.45, 1), align=1)
            total += n

    def _ring(self, cr, w, h, f):
        cx, cy, s = w / 2, h / 2, min(h - 40, 190)
        self._glow(cr, cx, cy, s * 0.95, f(0.0), 0.35)
        rounded(cr, cx - s / 2, cy - s / 2, s, s, 26)
        cr.set_source_rgb(0.08, 0.085, 0.11)
        cr.fill()
        for k in range(48):                                  # LEDs around the pump head
            p = k / 48
            ang = p * 2 * math.pi
            x = cx + math.cos(ang) * s * 0.56
            y = cy + math.sin(ang) * s * 0.56
            x = max(cx - s / 2 - 6, min(cx + s / 2 + 6, x))
            y = max(cy - s / 2 - 6, min(cy + s / 2 + 6, y))
            cr.set_source_rgb(*f(p))
            cr.arc(x, y, 4.2, 0, 2 * math.pi)
            cr.fill()
        rounded(cr, cx - s * 0.38, cy - s * 0.38, s * 0.76, s * 0.76, 10)
        cr.set_source_rgb(0.02, 0.022, 0.03)
        cr.fill()
        text(cr, "LCD", cx, cy - 8, 13, MONO, rgba=(0.3, 0.32, 0.4, 1), align=0.5)

    def _strips(self, cr, w, h, f):
        n = 6
        x0, x1 = w * 0.04, w * 0.96
        for r in range(n):
            y = h / 2 + (r - (n - 1) / 2) * 22
            for k in range(44):
                p = k / 43
                c = f((p + r * 0.04) % 1)
                x = x0 + (x1 - x0) * p
                self._glow(cr, x, y, 9, c, 0.25)
                cr.set_source_rgb(*c)
                cr.arc(x, y, 2.6, 0, 2 * math.pi)
                cr.fill()

    def _board(self, cr, w, h, f):
        bw, bh = min(w * 0.5, 360), h - 40
        x0, y0 = w / 2 - bw / 2, 20
        rounded(cr, x0, y0, bw, bh, 10)
        cr.set_source_rgb(0.07, 0.075, 0.1)
        cr.fill_preserve()
        cr.set_source_rgba(1, 1, 1, 0.08)
        cr.stroke()
        for i, (zx, zy, zw, zh) in enumerate(((0.06, 0.08, 0.28, 0.5), (0.62, 0.1, 0.05, 0.7), (0.06, 0.8, 0.88, 0.05))):
            c = f(i / 3)
            self._glow(cr, x0 + (zx + zw / 2) * bw, y0 + (zy + zh / 2) * bh, max(zw * bw, zh * bh) * 0.7, c, 0.35)
            rounded(cr, x0 + zx * bw, y0 + zy * bh, zw * bw, zh * bh, 5)
            cr.set_source_rgb(*c)
            cr.fill()
        text(cr, "ONBOARD", x0 + 0.06 * bw, y0 + 0.62 * bh, 10, MONO, rgba=(0.36, 0.38, 0.45, 1))

    def _dram(self, cr, w, h, f):
        for i in range(2):
            x = w / 2 + (i - 0.5) * 70
            rounded(cr, x - 18, 30, 36, h - 60, 5)
            cr.set_source_rgb(0.07, 0.075, 0.1)
            cr.fill()
            for k in range(10):
                c = f(k / 9)
                cr.set_source_rgb(*c)
                rounded(cr, x - 14, 36 + k * 9, 28, 6, 2)
                cr.fill()
            self._glow(cr, x, 70, 60, f(0.3), 0.3)

    def _keyboard(self, cr, w, h, f):
        cols, rows = 16, 5
        kw = min(34, (w * 0.95) / cols)
        x0 = w / 2 - cols * kw / 2
        y0 = h / 2 - rows * kw / 2
        for r in range(rows):
            for c in range(cols):
                col = f(c / cols)
                rounded(cr, x0 + c * kw + 2, y0 + r * kw + 2, kw - 4, kw - 4, 5)
                cr.set_source_rgba(*col, 0.85)
                cr.fill()

    def _mouse(self, cr, w, h, f):
        cx, cy = w / 2, h / 2
        self._glow(cr, cx, cy + 20, 110, f(0.5), 0.35)
        cr.save()
        cr.translate(cx, cy)
        cr.scale(1, 1.45)
        cr.arc(0, 0, 58, 0, 2 * math.pi)
        cr.restore()
        cr.set_source_rgb(0.08, 0.085, 0.11)
        cr.fill()
        cr.set_source_rgb(*f(0.2))
        cr.rectangle(cx - 3, cy - 70, 6, 30)
        cr.fill()
        cr.set_source_rgb(*f(0.8))
        cr.arc(cx, cy + 40, 12, 0, 2 * math.pi)
        cr.fill()

    def _bar(self, cr, w, h, f):
        for k in range(80):
            p = k / 79
            c = f(p)
            x = w * 0.1 + w * 0.8 * p
            self._glow(cr, x, h / 2, 16, c, 0.25)
            cr.set_source_rgb(*c)
            rounded(cr, x - 3, h / 2 - 16, 6, 32, 3)
            cr.fill()


class HueRing(Animated):
    """Color picker: drag around the ring for the hue; the orb in the middle shows the color.
    set_color('#rrggbb'); on_pick('#rrggbb') when the user picks (on release)."""

    def __init__(self, on_pick):
        super().__init__()
        self.set_size_request(260, 260)
        self.on_pick, self.h, self.s, self.v = on_pick, 0.75, 1.0, 1.0
        drag = Gtk.GestureDrag()
        drag.connect("drag-begin", lambda _g, x, y: self._at(x, y))
        drag.connect("drag-update", lambda g, dx, dy: self._at(g.get_start_point()[1] + dx, g.get_start_point()[2] + dy))
        drag.connect("drag-end", lambda *_: self.on_pick(self.hex()))
        self.add_controller(drag)

    def set_color(self, hexstr):
        import colorsys
        r, g, b = (int(hexstr[i:i + 2], 16) / 255 for i in (1, 3, 5))
        self.h, self.s, self.v = colorsys.rgb_to_hsv(r, g, b)

    def hex(self):
        import colorsys
        return "#%02x%02x%02x" % tuple(round(c * 255) for c in colorsys.hsv_to_rgb(self.h, self.s, self.v))

    def _at(self, x, y):
        w, h = self.get_width(), self.get_height()
        self.h = (math.atan2(y - h / 2, x - w / 2) / (2 * math.pi)) % 1.0
        self.s = max(self.s, 0.85)
        self.v = max(self.v, 0.85)

    def draw(self, cr, w, h, t):
        import colorsys
        cx, cy = w / 2, h / 2
        r = min(w, h) / 2 - 16
        for k in range(180):                                 # the hue ring
            a0 = k / 180 * 2 * math.pi
            cr.set_source_rgb(*colorsys.hsv_to_rgb(k / 180, 1, 1))
            cr.set_line_width(18)
            cr.arc(cx, cy, r, a0, a0 + 2 * math.pi / 180 + 0.01)
            cr.stroke()
        rgb = colorsys.hsv_to_rgb(self.h, self.s, self.v)
        DeviceHero._glow(cr, cx, cy, r * 0.85, rgb, 0.45)
        cr.set_source_rgb(0.04, 0.045, 0.065)
        cr.arc(cx, cy, r * 0.72, 0, 2 * math.pi)
        cr.fill()
        cr.set_source_rgb(*rgb)
        cr.arc(cx, cy, r * 0.48, 0, 2 * math.pi)
        cr.fill()
        ang = self.h * 2 * math.pi                            # the handle
        hx, hy = cx + math.cos(ang) * r, cy + math.sin(ang) * r
        cr.set_source_rgb(*colorsys.hsv_to_rgb(self.h, 1, 1))
        cr.arc(hx, hy, 11, 0, 2 * math.pi)
        cr.fill_preserve()
        cr.set_source_rgb(1, 1, 1)
        cr.set_line_width(3.5)
        cr.stroke()
        text(cr, self.hex().upper(), cx, cy + r * 0.52, 12, MONO, rgba=(0.6, 0.63, 0.7, 1), align=0.5)
