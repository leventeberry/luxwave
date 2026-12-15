"""Layouts that adapt to the room they get: wrapping rows, columns that stack, squares, items that drop out."""
import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gdk, Gtk  # noqa: E402

H, V = Gtk.Orientation.HORIZONTAL, Gtk.Orientation.VERTICAL


def _children(widget):
    c = widget.get_first_child()
    while c is not None:
        if c.should_layout():
            yield c
        c = c.get_next_sibling()


def _place(child, x, y, w, h):
    r = Gdk.Rectangle()
    r.x, r.y, r.width, r.height = int(x), int(y), max(0, int(w)), max(0, int(h))
    child.size_allocate(r, -1)


class _HeightForWidth(Gtk.LayoutManager):
    def do_get_request_mode(self, _widget):
        return Gtk.SizeRequestMode.HEIGHT_FOR_WIDTH


class WrapLayout(_HeightForWidth):
    """Children in a row that continue on the next line when full. halign=END pushes a child to the right."""

    def __init__(self, spacing=6, line_spacing=8):
        super().__init__()
        self.spacing, self.line_spacing = spacing, line_spacing

    def _lines(self, widget, width):
        lines, line, used = [], [], 0
        for c in _children(widget):
            low, nat = c.measure(H, -1)[:2]
            w = max(low, min(nat, width))
            if line and used + self.spacing + w > width:
                lines.append(line)
                line, used = [], 0
            used += w + (self.spacing if line else 0)
            line.append((c, w, c.measure(V, w)[1]))
        return lines + [line] if line else lines

    def do_measure(self, widget, orientation, for_size):
        sizes = [c.measure(H, -1)[:2] for c in _children(widget)]
        low = max((s[0] for s in sizes), default=0)
        nat = sum(s[1] for s in sizes) + self.spacing * max(0, len(sizes) - 1)
        if orientation == H:
            return low, max(low, nat), -1, -1
        lines = self._lines(widget, for_size if for_size >= 0 else nat)
        h = sum(max(i[2] for i in ln) for ln in lines) + self.line_spacing * max(0, len(lines) - 1)
        return h, h, -1, -1

    def do_allocate(self, widget, width, _height, _baseline):
        y = 0
        for line in self._lines(widget, width):
            tall = max(i[2] for i in line)
            x, spare = 0, width - sum(i[1] for i in line) - self.spacing * (len(line) - 1)
            for c, w, h in line:
                if c.get_halign() == Gtk.Align.END and spare > 0:
                    x, spare = x + spare, 0
                _place(c, x, y + (tall - h) // 2, w, h)
                x += w + self.spacing
            y += tall + self.line_spacing


class ColumnsLayout(_HeightForWidth):
    """Two children side by side when at least `wide` px are available, otherwise stacked.
    The `grow` child takes the room the other one (`side` px, or up to 42% of the width) leaves."""

    def __init__(self, wide, side=None, grow=0, spacing=16):
        super().__init__()
        self.wide, self.side, self.grow, self.spacing = wide, side, grow, spacing

    def _widths(self, kids, width):
        """Column widths, or None when stacked."""
        if len(kids) != 2 or width < self.wide:
            return None
        low, nat = kids[1 - self.grow].measure(H, -1)[:2]
        side = max(low, self.side or min(nat, int(width * 0.42)))
        rest = width - side - self.spacing
        if rest < kids[self.grow].measure(H, -1)[0]:
            return None
        return (rest, side) if self.grow == 0 else (side, rest)

    def do_measure(self, widget, orientation, for_size):
        kids = list(_children(widget))
        if orientation == H:
            sizes = [c.measure(H, -1)[:2] for c in kids]
            low = max((s[0] for s in sizes), default=0)
            return low, max(low, self.wide, sum(s[1] for s in sizes) + self.spacing), -1, -1
        widths = self._widths(kids, for_size if for_size >= 0 else self.wide)
        if widths:
            h = max(c.measure(V, w)[1] for c, w in zip(kids, widths))
        else:
            h = sum(c.measure(V, for_size)[1] for c in kids) + self.spacing * max(0, len(kids) - 1)
        return h, h, -1, -1

    def do_allocate(self, widget, width, height, _baseline):
        kids = list(_children(widget))
        widths = self._widths(kids, width)
        x = y = 0
        for i, c in enumerate(kids):
            if widths:
                _place(c, x, 0, widths[i], height)
                x += widths[i] + self.spacing
            else:
                h = c.measure(V, width)[1]
                _place(c, 0, y, width, h)
                y += h + self.spacing


class SquareLayout(_HeightForWidth):
    """Keeps its child square: `size` px when there's room, smaller when there isn't."""

    def __init__(self, size, smallest=180):
        super().__init__()
        self.size, self.smallest = size, min(size, smallest)

    def do_measure(self, _widget, orientation, for_size):
        if orientation == H:
            return self.smallest, self.size, -1, -1
        if for_size < 0:
            return self.smallest, self.size, -1, -1
        side = min(self.size, for_size)
        return side, side, -1, -1

    def do_allocate(self, widget, width, height, _baseline):
        side = min(width, height)
        for c in _children(widget):
            c.measure(H, -1)
            _place(c, (width - side) / 2, (height - side) / 2, side, side)


class FitLayout(Gtk.LayoutManager):
    """A row that shows as many children as fit and hides the rest."""

    def __init__(self, spacing=8):
        super().__init__()
        self.spacing = spacing

    def do_measure(self, widget, orientation, _for_size):
        sizes = [c.measure(orientation, -1)[:2] for c in _children(widget)]
        if orientation == H:
            return 0, sum(s[1] for s in sizes) + self.spacing * max(0, len(sizes) - 1), -1, -1
        h = max((s[1] for s in sizes), default=0)
        return h, h, -1, -1

    def do_allocate(self, widget, width, height, _baseline):
        x, full = 0, False
        for c in _children(widget):
            w = c.measure(H, -1)[1]
            full = full or x + w > width
            c.set_child_visible(not full)
            if not full:
                _place(c, x, 0, w, height)
                x += w + self.spacing


class HeroLayout(_HeightForWidth):
    """Device header: drawing, title and stats. Wide: title left, stats right, drawing between them.
    Narrow: the title on top, the drawing under it, no stats."""

    WIDE, HEIGHT, ART = 760, 250, 170

    def do_measure(self, widget, orientation, for_size):
        _art, title, _stats = _children(widget)
        if orientation == H:
            return title.measure(H, -1)[0], self.WIDE, -1, -1
        h = self.HEIGHT if for_size < 0 or for_size >= self.WIDE else title.measure(V, for_size)[1] + self.ART
        return h, h, -1, -1

    def do_allocate(self, widget, width, height, _baseline):
        art, title, stats = _children(widget)
        wide = width >= self.WIDE
        art.full = not wide
        stats.set_child_visible(wide)
        if wide:
            _place(art, 0, 0, width, height)
            sw = stats.measure(H, -1)[1]
            tw = max(title.measure(H, -1)[0], min(title.measure(H, -1)[1], width - sw))
            _place(title, 0, 0, tw, title.measure(V, tw)[1])
            sh = stats.measure(V, sw)[1]
            _place(stats, width - sw, (height - sh) / 2, sw, sh)
        else:
            th = title.measure(V, width)[1]
            _place(title, 0, 0, width, th)
            _place(art, 0, th, width, height - th)


class StudioLayout(Gtk.LayoutManager):
    """Theme studio: layers | canvas | settings; in a small window the canvas sits above the two panels."""

    WIDE, LEFT, RIGHT = 1000, 270, 350

    def do_measure(self, widget, orientation, _for_size):
        left, canvas, right = _children(widget)
        if orientation == H:
            return left.measure(H, -1)[0] + right.measure(H, -1)[0], self.WIDE, -1, -1
        return 320, 700, -1, -1

    def do_allocate(self, widget, width, height, _baseline):
        left, canvas, right = _children(widget)
        lmin, rmin = left.measure(H, -1)[0], right.measure(H, -1)[0]
        if width >= self.WIDE:
            lw, rw = max(self.LEFT, lmin), max(self.RIGHT, rmin)
            _place(left, 0, 0, lw, height)
            _place(canvas, lw, 0, width - lw - rw, height)
            _place(right, width - rw, 0, rw, height)
        else:
            ph = max(left.measure(V, -1)[0], int(height * 0.45))
            lw = max(lmin, min(int(width * 0.42), width - rmin))
            _place(canvas, 0, 0, width, height - ph)
            _place(left, 0, height - ph, lw, ph)
            _place(right, lw, height - ph, width - lw, ph)


def box(layout, *children, **kw):
    """A container using one of the layouts above."""
    b = Gtk.Box(**kw)
    b.set_layout_manager(layout)
    for c in children:
        b.append(c)
    return b


def wheel_scrolls_page(widget):
    """Sliders and number fields normally grab the mouse wheel; let it scroll the page instead."""
    if isinstance(widget, (Gtk.Scale, Gtk.SpinButton)):
        ctrls = widget.observe_controllers()
        for c in [ctrls.get_item(i) for i in range(ctrls.get_n_items())]:
            if isinstance(c, Gtk.EventControllerScroll):
                widget.remove_controller(c)
    c = widget.get_first_child()
    while c is not None:
        wheel_scrolls_page(c)
        c = c.get_next_sibling()
