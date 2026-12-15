"""Screen theme editor: drag elements on a live canvas, edit properties, see it on the real screen."""
import copy
import json
import os
import time

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, GLib, Gtk  # noqa: E402

from .. import engine  # noqa: E402
from ..sensors import Stats  # noqa: E402
from ..themes import Renderer, export_theme, flat_values, save_theme  # noqa: E402
from ..themes import screens  # noqa: E402
from . import layouts, widgets  # noqa: E402
from .snap import snap  # noqa: E402
from .util import copy_into, hex_rgba, pick_file, rgba_hex  # noqa: E402

VIEW_DEFAULTS = {"show_grid": False, "snap_grid": False, "guides": True, "grid": 20}

VALUES = [("cpu.temp", "CPU temperature"), ("cpu.load", "CPU load"), ("gpu.temp", "GPU temperature"),
          ("gpu.load", "GPU load"), ("ram.used", "Memory used"), ("liquid.temp", "Coolant temperature"),
          ("pump.rpm", "Pump speed (RPM)"), ("fan1.rpm", "Fans, port 1 (RPM)"), ("fan2.rpm", "Fans, port 2 (RPM)"),
          ("cpu.freq", "CPU clock (GHz)")]
PLACEHOLDERS = [("Time", "{time:%H:%M}"), ("Date", "{date:%A %d %B}"), ("CPU temp", "{cpu.temp:.0f}°"),
                ("CPU load", "{cpu.load:.0f}%"), ("CPU clock", "{cpu.freq:.1f} GHz"), ("GPU temp", "{gpu.temp:.0f}°"),
                ("GPU load", "{gpu.load:.0f}%"), ("GPU name", "{gpu.name}"), ("Memory", "{ram.used:.0f}%"),
                ("Coolant temp", "{liquid.temp:.1f}°"), ("Pump speed", "{pump.rpm:.0f} rpm"),
                ("Fan speed (port 1)", "{fan1.rpm:.0f} rpm")]
COLOR_MODES = [("accent", "Lighting color"), ("heat", "Lighting color → hot"), ("temperature", "Heat (cool → hot)"),
               ("gradient", "Lighting color → heat"), ("custom", "Custom color")]
NEW = {
    "text": {"type": "text", "text": "Hello", "x": 240, "y": 240, "size": 32, "weight": "bold", "align": "center"},
    "gauge": {"type": "gauge", "value": "cpu.temp", "x": 240, "y": 240, "radius": 80, "thickness": 12,
              "min": 20, "max": 100, "color": {"from": "accent", "to": "temperature"}, "glow": True,
              "show_value": True},
    "bar": {"type": "bar", "value": "ram.used", "x": 90, "y": 400, "w": 300, "h": 10, "color": "accent"},
    "circle": {"type": "circle", "x": 240, "y": 240, "radius": 40, "color": "accent", "fill": True},
    "image": {"type": "image", "src": "", "x": 140, "y": 140, "w": 200, "h": 200, "fit": "contain"},
}
KIND_NAMES = {"text": "Text", "gauge": "Gauge", "bar": "Bar", "circle": "Circle",
              "image": "Picture / GIF / video"}
ICONS = {"text": "format-text-bold-symbolic", "gauge": "power-profile-performance-symbolic", "bar": "view-continuous-symbolic",
         "circle": "media-record-symbolic", "image": "image-x-generic-symbolic"}


TOKEN_NAMES = {"time": "Clock", "date": "Date", **{k: v for k, v in VALUES}, "gpu.name": "GPU name"}
TOKEN_NAMES.update({"cpu.temp": "CPU temperature", "cpu.load": "CPU load", "gpu.temp": "GPU temperature",
                    "gpu.load": "GPU load", "ram.used": "Memory", "liquid.temp": "Coolant temperature",
                    "pump.rpm": "Pump speed", "cpu.freq": "CPU clock"})


def layer_name(el):
    """A readable layer name: the user's own name, else what the layer shows (never raw {codes})."""
    import re
    if el.get("name"):
        return el["name"]
    t = el.get("type", "")
    if t == "text":
        text = el.get("text", "")
        keys = re.findall(r"\{([a-z_.0-9]+)", text)
        if keys:
            return " · ".join(dict.fromkeys(TOKEN_NAMES.get(k, k) for k in keys))
        text = text.strip()
        if len(text) <= 3 and not text.isalnum():
            return {"°": "Degree sign", "%": "Percent sign"}.get(text, f"Symbol {text}")
        return f"Label “{text[:24]}”" if text else "Text"
    if t in ("gauge", "bar"):
        what = TOKEN_NAMES.get(el.get("value"), "")
        return f"{what} {'ring' if t == 'gauge' else 'bar'}" if what else t.capitalize()
    if t == "image":
        return os.path.basename(el.get("src", "")) or "Image"
    if t == "circle":
        return "Ring" if el.get("fill") is False else "Circle"
    return t.capitalize()


class Editor(Adw.Window):
    def __init__(self, parent, theme, screen_id, store, accent=(0.63, 0.0, 1.0)):
        super().__init__(transient_for=parent, modal=False, default_width=1280, default_height=820,
                         title=f"Edit theme · {theme.name}")
        self.theme, self.screen_id, self.store = theme, screen_id, store
        self.renderer = Renderer(theme, accent)
        self.stats = Stats()
        self.sel = None
        self._save_timer = 0
        self._drag_origin = None
        self._guides = []
        self._building = False
        self.view = dict(VIEW_DEFAULTS, **store.data.get("editor", {}))
        self.screen = screens.get(screens.FOR_DRIVER.get(screen_id.split(":")[0], screens.DEFAULT))
        self._px = None

        self._history, self._future = [json.dumps(theme.data)], []
        self.set_default_size(1500, 940)
        self.set_size_request(570, 560)

        # top toolbar: name · add tools · undo/redo · export
        top = layouts.box(layouts.WrapLayout(24), css_classes=["topbar"])
        title, tail = Gtk.Box(spacing=12), Gtk.Box(spacing=12, halign=Gtk.Align.END)
        logo = Gtk.Box(spacing=10, css_classes=["logo"], margin_top=0, margin_bottom=0)
        logo.append(Gtk.Box(css_classes=["logo-mark"], valign=Gtk.Align.CENTER))
        logo.append(Gtk.Label(label="Theme studio"))
        title.append(logo)
        self.name_chip = widgets.chip(f"{GLib.markup_escape_text(theme.name)} · saved")
        self.name_chip.label.set_ellipsize(3)
        title.append(self.name_chip)
        top.append(title)
        strip = Gtk.Box(spacing=4, css_classes=["toolstrip"])
        for kind in ("text", "gauge", "bar", "circle", "image"):
            b = Gtk.Button(icon_name=ICONS[kind], css_classes=["tool"], tooltip_text=f"Add {KIND_NAMES[kind].lower()}")
            b.connect("clicked", lambda *_, k=kind: self._add(k))
            strip.append(b)
        top.append(strip)
        top.append(tail)
        for icon, tip, fn in (("edit-undo-symbolic", "Undo (Ctrl+Z)", self.undo),
                              ("edit-redo-symbolic", "Redo (Ctrl+Shift+Z)", self.redo)):
            b = Gtk.Button(icon_name=icon, css_classes=["tool"], tooltip_text=tip)
            b.connect("clicked", lambda *_, fn=fn: fn())
            tail.append(b)
        exp = Gtk.Button(label="Export .lxtheme", css_classes=["lux"], valign=Gtk.Align.CENTER,
                         tooltip_text="Save a shareable .lxtheme file")
        exp.connect("clicked", lambda *_: self._export())
        tail.append(exp)
        tail.append(Gtk.WindowControls(side=Gtk.PackType.END, valign=Gtk.Align.CENTER))

        body = layouts.box(layouts.StudioLayout(), vexpand=True)
        # layers
        left = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, css_classes=["side-panel"], hexpand=False)
        left.append(Gtk.Label(label="LAYERS", xalign=0, css_classes=["section-title"], margin_top=0))
        self.layers = Gtk.ListBox(css_classes=["layers"])
        self.layers.connect("row-selected", self._layer_selected)
        left.append(Gtk.ScrolledWindow(child=self.layers, vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER,
                                       propagate_natural_width=False))
        tools = Gtk.Box(spacing=6, halign=Gtk.Align.CENTER)
        for icon, tip, fn in (("go-up-symbolic", "Bring forward", lambda: self._move(1)),
                              ("go-down-symbolic", "Send backward", lambda: self._move(-1)),
                              ("edit-copy-symbolic", "Duplicate (Ctrl+D)", self._dup),
                              ("user-trash-symbolic", "Delete", self._delete)):
            b = Gtk.Button(icon_name=icon, tooltip_text=tip, css_classes=["flat", "circular"])
            b.connect("clicked", lambda *_, fn=fn: fn())
            tools.append(b)
        left.append(tools)
        left.append(Gtk.Label(label="BACKGROUND", xalign=0, css_classes=["section-title"]))
        bgb = Gtk.Button(css_classes=["layer-btn"], tooltip_text="Background color, picture, GIF or video")
        bgrow = Gtk.Box(spacing=10)
        bgrow.append(Gtk.Image(icon_name="image-x-generic-symbolic", css_classes=["layer-icon"]))
        bgrow.append(Gtk.Label(label="Background & glow", xalign=0, hexpand=True))
        bgb.set_child(bgrow)
        bgb.connect("clicked", lambda *_: self._select(None))
        left.append(bgb)
        body.append(left)

        # canvas
        self.canvas = Gtk.DrawingArea(hexpand=True, vexpand=True)
        self.canvas.set_draw_func(self._draw)
        self.canvas.add_tick_callback(lambda *_: (self.canvas.queue_draw(), True)[1])
        click = Gtk.GestureClick()
        click.connect("pressed", self._click)
        self.canvas.add_controller(click)
        drag = Gtk.GestureDrag()
        drag.connect("drag-begin", self._drag_begin)
        drag.connect("drag-update", self._drag_update)
        drag.connect("drag-end", self._drag_end)
        self.canvas.add_controller(drag)
        self.canvas.set_focusable(True)
        keys = Gtk.EventControllerKey()
        keys.connect("key-pressed", self._key)
        self.add_controller(keys)
        body.append(self.canvas)

        # inspector
        self.props = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10, margin_top=4)
        sc = Gtk.ScrolledWindow(child=self.props, hscrollbar_policy=Gtk.PolicyType.NEVER, css_classes=["side-panel"],
                                hexpand=False, propagate_natural_width=False)
        body.append(sc)

        # bottom bar: preview on · grid · snap · guides · live on pump
        bottom = layouts.box(layouts.WrapLayout(10), css_classes=["bottombar"])
        bottom.append(Gtk.Label(label="PREVIEW ON", css_classes=["section-title"], margin_top=0))
        names = [f"{s.name} · {s.inches}\" {s.shape} · {s.w}×{s.h}" for s in screens.SCREENS]
        pick = Gtk.DropDown(model=Gtk.StringList.new(names), tooltip_text="Preview how the theme looks on other AIO screens")
        pick.set_selected([s.id for s in screens.SCREENS].index(self.screen.id))
        pick.connect("notify::selected", lambda d, _p: self._set_screen(screens.SCREENS[d.get_selected()]))
        bottom.append(pick)
        for key, label in (("show_grid", "▦ grid"), ("snap_grid", "⌗ snap to grid"), ("guides", "◎ smart guides")):
            t = Gtk.ToggleButton(label=label, css_classes=["seg-chip"], active=self.view[key])
            t.connect("toggled", lambda b, key=key: self._set_view(key, b.get_active()))
            bottom.append(t)
        bottom.append(self._view_menu())
        live = Gtk.Box(spacing=10, halign=Gtk.Align.END)
        live.append(Gtk.Label(label="Live on pump", css_classes=["mono"]))
        bottom.append(live)
        self.live = Gtk.Switch(valign=Gtk.Align.CENTER)
        self.live.connect("notify::active", self._toggle_live)
        live.append(self.live)

        main = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        main.append(Gtk.WindowHandle(child=top))
        main.append(body)
        main.append(bottom)
        backdrop = widgets.Backdrop(tuple(accent)[:3])
        backdrop.glow = (0.5, 0.5)
        overlay = Gtk.Overlay(child=backdrop)
        overlay.add_overlay(main)
        self.set_content(overlay)
        self.connect("close-request", self._close)
        self._refresh_layers()
        self._show_props()

    # ---------- undo / redo ----------
    def _remember(self):
        snap = json.dumps(self.theme.data)
        if snap != self._history[-1]:
            self._history.append(snap)
            del self._history[:-100]
            self._future.clear()

    def _restore(self, snap):
        self.theme.data.clear()
        self.theme.data.update(json.loads(snap))
        self.renderer.images.clear()
        self.sel = None
        save_theme(self.theme)
        self._refresh_layers()
        self._show_props()

    def undo(self):
        self._remember()
        if len(self._history) > 1:
            self._future.append(self._history.pop())
            self._restore(self._history[-1])

    def redo(self):
        if self._future:
            self._history.append(self._future.pop())
            self._restore(self._history[-1])

    def _set_view(self, key, value):
        self.view[key] = value
        self.store.data["editor"] = dict(self.view)
        self.store.save()

    # ---------- data helpers ----------
    @property
    def elements(self):
        return self.theme.data["elements"]

    def _schedule_save(self):
        if self._save_timer:
            GLib.source_remove(self._save_timer)
        self._save_timer = GLib.timeout_add(250, self._save)

    def _save(self):
        self._save_timer = 0
        save_theme(self.theme)
        self._remember()
        return False

    def _changed(self, refresh_layers=False):
        self._schedule_save()
        if refresh_layers:
            self._refresh_layers()

    # ---------- canvas ----------
    def _geom(self, w, h):
        design = float(self.theme.data.get("size") or 480)
        _frame, (ox, oy, side) = screens.layout(self.screen, w, h, margin=64)
        return ox, oy, side, side / design

    def _draw(self, _a, cr, w, h):
        import cairo
        ox, oy, side, k = self._geom(w, h)
        (fx, fy, fw, fh), _sq = screens.layout(self.screen, w, h, margin=64)
        # the pump's bezel around the screen
        pad = 26
        bez = cairo.LinearGradient(0, fy - pad, 0, fy + fh + pad)
        bez.add_color_stop_rgb(0, 0.125, 0.137, 0.176)
        bez.add_color_stop_rgb(1, 0.047, 0.051, 0.07)
        if self.screen.shape == "round":
            cr.arc(fx + fw / 2, fy + fh / 2, min(fw, fh) / 2 + pad, 0, 6.2832)
        else:
            widgets.rounded(cr, fx - pad, fy - pad, fw + 2 * pad, fh + 2 * pad, 36)
        cr.set_source(bez)
        cr.fill()
        # the screen itself: black where the square design doesn't reach (rectangular screens)
        cr.set_source_rgb(0, 0, 0)
        cr.rectangle(fx, fy, fw, fh)
        cr.fill()
        # draw at the screen's real pixel count, then scale up: low-res screens look as blocky as they are
        px = min(self.screen.w, self.screen.h)
        if self._px is None or self._px.get_width() != px:
            self._px = cairo.ImageSurface(cairo.FORMAT_RGB24, px, px)
        self.renderer.draw(cairo.Context(self._px), px, flat_values(self.stats.values), time.monotonic())
        cr.save()
        cr.translate(ox, oy)
        cr.rectangle(0, 0, side, side)
        cr.clip()
        cr.save()
        cr.scale(side / px, side / px)
        cr.set_source_surface(self._px, 0, 0)
        # low-resolution screens look as blocky as they really are; full-resolution ones stay smooth
        cr.get_source().set_filter(cairo.FILTER_NEAREST if px < 400 and side / px >= 1.5 else cairo.FILTER_GOOD)
        cr.paint()
        cr.restore()
        if self.view["show_grid"]:
            g = max(2, int(self.view["grid"]))
            design = float(self.theme.data.get("size") or 480)
            cr.set_line_width(1)
            for i in range(1, int(design // g) + 1):
                v = i * g * k
                cr.set_source_rgba(1, 1, 1, 0.22 if abs(i * g - design / 2) < 0.5 else 0.07)
                cr.move_to(v, 0)
                cr.line_to(v, side)
                cr.move_to(0, v)
                cr.line_to(side, v)
                cr.stroke()
        cr.set_source_rgba(1.0, 0.18, 0.46, 0.95)           # smart guides
        cr.set_line_width(1.5)
        for axis, pos in self._guides:
            v = pos * k
            cr.move_to(v, 0) if axis == "v" else cr.move_to(0, v)
            cr.line_to(v, side) if axis == "v" else cr.line_to(side, v)
            cr.stroke()
        cr.restore()
        if self.screen.shape == "round":                   # dim what a round screen cuts off
            r = min(fw, fh) / 2
            cr.save()
            cr.set_fill_rule(cairo.FILL_RULE_EVEN_ODD)
            cr.rectangle(fx, fy, fw, fh)
            cr.arc(fx + fw / 2, fy + fh / 2, r, 0, 6.2832)
            cr.set_source_rgba(0.05, 0.05, 0.07, 0.82)
            cr.fill()
            cr.restore()
            cr.arc(fx + fw / 2, fy + fh / 2, r, 0, 6.2832)
        else:
            cr.rectangle(fx, fy, fw, fh)
        cr.set_source_rgba(1, 1, 1, 0.18)
        cr.set_line_width(2)
        cr.stroke()
        if self.sel is not None and self.sel in self.renderer.boxes:
            x, y, bw, bh = self._sel_rect()
            ar, ag, ab = self.renderer.accent
            cr.set_source_rgba(min(1, ar + 0.3), min(1, ag + 0.3), min(1, ab + 0.1), 0.95)
            cr.set_line_width(1.5)
            cr.rectangle(x, y, bw, bh)
            cr.stroke()
            for hx, hy in self._handles():                  # resize handles
                cr.rectangle(hx - 5, hy - 5, 10, 10)
                cr.set_source_rgb(1, 1, 1)
                cr.fill_preserve()
                cr.set_source_rgb(ar, ag, ab)
                cr.set_line_width(1.5)
                cr.stroke()
            el = self.elements[self.sel]
            _bx, _by, dw, dh = self.renderer.boxes[self.sel]
            tag = f"{layer_name(el)} · {dw:.0f} × {dh:.0f}"
            tw, th = widgets.text(cr, tag, 0, -100, 11, widgets.MONO)       # measure
            widgets.rounded(cr, x, y - th - 12, tw + 14, th + 6, 5)
            cr.set_source_rgb(ar, ag, ab)
            cr.fill()
            widgets.text(cr, tag, x + 7, y - th - 9, 11, widgets.MONO, rgba=(1, 1, 1, 1))

    def _hit(self, px, py):
        w, h = self.canvas.get_width(), self.canvas.get_height()
        ox, oy, side, k = self._geom(w, h)
        x, y = (px - ox) / k, (py - oy) / k
        for i in sorted(self.renderer.boxes, reverse=True):     # topmost first
            bx, by, bw, bh = self.renderer.boxes[i]
            if bx - 6 <= x <= bx + bw + 6 and by - 6 <= y <= by + bh + 6:
                return i
        return None

    def _click(self, _g, _n, x, y):
        self.canvas.grab_focus()
        self._select(self._hit(x, y))

    def _sel_rect(self):
        """The selected element's box on screen (canvas pixels), with a little breathing room."""
        ox, oy, _side, k = self._geom(self.canvas.get_width(), self.canvas.get_height())
        x, y, bw, bh = self.renderer.boxes[self.sel]
        return ox + x * k - 6, oy + y * k - 6, bw * k + 12, bh * k + 12

    def _handles(self):
        x, y, w, h = self._sel_rect()
        return [(x, y), (x + w, y), (x, y + h), (x + w, y + h)]

    def _resize_begin(self, px, py):
        if self.sel is None or self.sel not in self.renderer.boxes:
            return False
        for n, (hx, hy) in enumerate(self._handles()):
            if abs(px - hx) < 9 and abs(py - hy) < 9:
                el = self.elements[self.sel]
                self._resizing = (n, dict(el), self.renderer.boxes[self.sel])
                return True
        return False

    def _resize_update(self, dx, dy):
        n, start, box = self._resizing
        _, _, _, k = self._geom(self.canvas.get_width(), self.canvas.get_height())
        sx = (1 if n in (1, 3) else -1) * dx / k                 # growing outward is positive
        sy = (1 if n in (2, 3) else -1) * dy / k
        el = self.elements[self.sel]
        t = el["type"]
        grow = max(0.1, 1 + max(sx / max(box[2], 1), sy / max(box[3], 1)))
        if t == "text":
            el["size"] = max(6, round(float(start.get("size", 20)) * grow))
        elif t in ("gauge", "circle"):
            el["radius"] = max(5, round(float(start.get("radius", 50)) * grow))
            if t == "gauge":
                el["thickness"] = max(1, round(float(start.get("thickness", 14)) * grow))
        else:
            el["w"] = max(4, round(float(start.get("w", 100)) + sx))
            el["h"] = max(2, round(float(start.get("h", 100)) + sy))

    def _drag_begin(self, _g, x, y):
        self._resizing = None
        if self._resize_begin(x, y):
            return
        i = self._hit(x, y)
        self._drag_origin = None
        if i is not None:
            self._select(i)
            el = self.elements[i]
            self._drag_origin = (float(el.get("x", 0)), float(el.get("y", 0)), self.renderer.boxes.get(i))

    def _drag_update(self, g, dx, dy):
        if getattr(self, "_resizing", None):
            self._resize_update(dx, dy)
            return
        if self._drag_origin is None or self.sel is None:
            return
        _, _, _, k = self._geom(self.canvas.get_width(), self.canvas.get_height())
        ox, oy, box = self._drag_origin
        mx, my = dx / k, dy / k
        free = bool(g.get_current_event_state() & Gdk.ModifierType.ALT_MASK)   # hold Alt: no snapping
        if box and not free:
            others = [b for j, b in self.renderer.boxes.items() if j != self.sel]
            (x, y), self._guides = snap((ox + mx, oy + my), (box[0] + mx, box[1] + my, box[2], box[3]), others,
                                        float(self.theme.data.get("size") or 480),
                                        grid=int(self.view["grid"]) if self.view["snap_grid"] else 0,
                                        guides=self.view["guides"])
        else:
            (x, y), self._guides = (round(ox + mx), round(oy + my)), []
        el = self.elements[self.sel]
        el["x"], el["y"] = x, y
        self._sync_xy()

    def _drag_end(self, *_):
        self._guides = []
        if getattr(self, "_resizing", None):
            self._resizing = None
            self._show_props()
        self._schedule_save()

    def _key(self, _c, keyval, _code, state):
        """Arrow keys nudge (Shift = 10 px), Delete removes, Ctrl+D duplicates, Ctrl+Z / Ctrl+Shift+Z undo / redo."""
        name = Gdk.keyval_name(keyval)
        ctrl = state & Gdk.ModifierType.CONTROL_MASK
        if ctrl and name in ("z", "Z"):
            (self.redo if state & Gdk.ModifierType.SHIFT_MASK else self.undo)()
            return True
        if self.sel is None or isinstance(self.get_focus(), (Gtk.Text, Gtk.Entry)):
            return False
        step = 10 if state & Gdk.ModifierType.SHIFT_MASK else 1
        moves = {"Left": (-step, 0), "Right": (step, 0), "Up": (0, -step), "Down": (0, step)}
        if name in moves:
            el = self.elements[self.sel]
            el["x"] = int(el.get("x", 0)) + moves[name][0]
            el["y"] = int(el.get("y", 0)) + moves[name][1]
            self._sync_xy()
            self._changed()
        elif name in ("Delete", "BackSpace"):
            self._delete()
        elif name == "d" and state & Gdk.ModifierType.CONTROL_MASK:
            self._dup()
        else:
            return False
        return True

    def _set_screen(self, screen):
        self.screen = screen
        self.canvas.queue_draw()

    def _view_menu(self):
        """Header menu: grid display, snap to grid, smart guides, grid size (remembered between sessions)."""
        def save():
            self.store.data["editor"] = dict(self.view)
            self.store.save()
        box = Gtk.ListBox(css_classes=["boxed-list"], selection_mode=Gtk.SelectionMode.NONE,
                          margin_top=6, margin_bottom=6, margin_start=6, margin_end=6, width_request=300)
        for key, title, sub in (("show_grid", "Show grid", None), ("snap_grid", "Snap to grid", None),
                                ("guides", "Smart guides", "Line up with the center, edges and other elements")):
            row = Adw.SwitchRow(title=title, subtitle=sub or "", active=self.view[key])
            row.connect("notify::active", lambda r, _p, key=key: (self.view.__setitem__(key, r.get_active()), save()))
            box.append(row)
        size = Adw.SpinRow.new_with_range(5, 120, 5)
        size.set_title("Grid size")
        size.set_value(self.view["grid"])
        size.connect("notify::value", lambda r, _p: (self.view.__setitem__("grid", int(r.get_value())), save()))
        box.append(size)
        tip = Gtk.Label(label="Hold Alt while dragging to place freely. Arrow keys nudge (Shift = 10 px).",
                        wrap=True, xalign=0, max_width_chars=36, css_classes=["dim-label", "caption"],
                        margin_start=8, margin_end=8, margin_bottom=8)
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        outer.append(box)
        outer.append(tip)
        return Gtk.MenuButton(icon_name="view-grid-symbolic", tooltip_text="Grid & snapping",
                              popover=Gtk.Popover(child=outer))

    # ---------- layers ----------
    def _label(self, el):
        return layer_name(el)

    def _refresh_layers(self):
        self._building = True
        self.layers.remove_all()
        for i in reversed(range(len(self.elements))):           # top of list = drawn last = on top
            el = self.elements[i]
            row = Gtk.ListBoxRow()
            line = Gtk.Box(spacing=10)
            line.append(Gtk.Image(icon_name=ICONS.get(el["type"], "applications-graphics-symbolic"),
                                  css_classes=["layer-icon"]))
            line.append(Gtk.Label(label=self._label(el), xalign=0, hexpand=True, ellipsize=3))
            live = self._live_hint(el)
            if live:
                line.append(Gtk.Label(label=live, css_classes=["mono", "dim", "layer-live"]))
            row.set_child(line)
            row.index = i
            self.layers.append(row)
            if i == self.sel:
                self.layers.select_row(row)
        self._building = False

    def _live_hint(self, el):
        """'live · 47°' for layers that show a reading, or a hint like 'spin'."""
        import re
        keys = [el["value"]] if el.get("value") and el["type"] in ("gauge", "bar") else \
            re.findall(r"\{([a-z_.0-9]+)", el.get("text", ""))
        vals = flat_values(self.stats.values)
        for k in keys:
            v = vals.get(k)
            if k in ("time", "date"):
                return "live"
            if isinstance(v, (int, float)):
                unit = "°" if "temp" in k else ("%" if k in ("cpu.load", "gpu.load", "ram.used") else "")
                return f"live · {v:.0f}{unit}"
        if el.get("spin"):
            return "spin"
        return ""

    def _layer_selected(self, _lb, row):
        if not self._building and row is not None:
            self._select(row.index, from_list=True)

    def _select(self, i, from_list=False):
        self.sel = i
        if not from_list:
            self._refresh_layers()
        self._show_props()

    def _add(self, kind):
        el = copy.deepcopy(NEW[kind])
        self.elements.append(el)
        self.sel = len(self.elements) - 1
        self._changed(refresh_layers=True)
        self._show_props()
        if kind == "image":
            self._pick_image(el)

    def _move(self, step):
        i = self.sel
        if i is None or not 0 <= i + step < len(self.elements):
            return
        e = self.elements
        e[i], e[i + step] = e[i + step], e[i]
        self.sel = i + step
        self._changed(refresh_layers=True)

    def _dup(self):
        if self.sel is None:
            return
        el = copy.deepcopy(self.elements[self.sel])
        el["x"] = el.get("x", 0) + 12
        el["y"] = el.get("y", 0) + 12
        self.elements.append(el)
        self.sel = len(self.elements) - 1
        self._changed(refresh_layers=True)
        self._show_props()

    def _delete(self):
        if self.sel is None:
            return
        del self.elements[self.sel]
        self.sel = None
        self._changed(refresh_layers=True)
        self._show_props()

    # ---------- properties ----------
    def _clear_props(self):
        while (c := self.props.get_first_child()) is not None:
            self.props.remove(c)

    def _group(self, title):
        self.props.append(Gtk.Label(label=title.upper(), xalign=0, css_classes=["section-title"]))
        lb = Gtk.ListBox(css_classes=["boxed-list"], selection_mode=Gtk.SelectionMode.NONE)
        self.props.append(lb)
        return lb

    def _spin(self, lb, el, key, title, lo, hi, step=1, digits=0, default=0):
        row = Adw.SpinRow.new_with_range(lo, hi, step)
        row.set_title(title)
        row.set_digits(digits)
        row.set_value(float(el.get(key, default)))

        def changed(r, _p):
            el[key] = round(r.get_value(), digits) if digits else int(r.get_value())
            self._changed(refresh_layers=key in ("text",))
        row.connect("notify::value", changed)
        lb.append(row)
        if key in ("x", "y"):
            setattr(self, f"_spin_{key}", row)
        if key == "segments":
            row.connect("notify::value", lambda *_: GLib.idle_add(self._show_props))
        return row

    def _sync_xy(self):
        el = self.elements[self.sel]
        for key in ("x", "y"):
            row = getattr(self, f"_spin_{key}", None)
            if row is not None and int(row.get_value()) != int(el.get(key, 0)):
                row.set_value(el.get(key, 0))

    def _switch(self, lb, el, key, title, default=False):
        row = Adw.SwitchRow(title=title, active=bool(el.get(key, default)))
        row.connect("notify::active", lambda r, _p: (el.__setitem__(key, r.get_active()), self._changed(),
                                                       key == "show_value" and GLib.idle_add(self._show_props)))
        lb.append(row)

    def _choice(self, lb, el, key, title, options, default):
        row = Adw.ComboRow(title=title, model=Gtk.StringList.new([label for _, label in options]))
        keys = [k for k, _ in options]
        cur = el.get(key, default)
        row.set_selected(keys.index(cur) if cur in keys else 0)

        def changed(r, _p):
            val = keys[r.get_selected()]
            if val is None:
                el.pop(key, None)
            else:
                el[key] = val
            self._changed(refresh_layers=True)
        row.connect("notify::selected", changed)
        lb.append(row)

    def _color(self, lb, el, key, title, allow_gradient=False, default="#ffffff"):
        spec = el.get(key, default)
        modes = [m for m in COLOR_MODES if allow_gradient or m[0] != "gradient"]
        if isinstance(spec, dict):
            cur = "gradient"
        elif spec in ("accent", "heat", "temperature"):
            cur = spec
        else:
            cur = "custom"
        row = Adw.ComboRow(title=title, model=Gtk.StringList.new([m[1] for m in modes]))
        row.set_selected([m[0] for m in modes].index(cur))
        btn = Gtk.ColorDialogButton(dialog=Gtk.ColorDialog(with_alpha=False), valign=Gtk.Align.CENTER)
        btn.set_rgba(hex_rgba(spec if isinstance(spec, str) else "#ffffff"))
        btn.set_visible(cur == "custom")
        row.add_suffix(btn)

        def mode_changed(r, _p):
            m = modes[r.get_selected()][0]
            btn.set_visible(m == "custom")
            el[key] = ({"from": "accent", "to": "temperature"} if m == "gradient"
                       else rgba_hex(btn.get_rgba()) if m == "custom" else m)
            self._changed()
        row.connect("notify::selected", mode_changed)
        btn.connect("notify::rgba", lambda b, _p: (el.__setitem__(key, rgba_hex(b.get_rgba())), self._changed()))
        lb.append(row)

    def _show_props(self):
        self._clear_props()
        self._spin_x = self._spin_y = None
        if self.sel is None or self.sel >= len(self.elements):
            self._theme_props()
            return
        el = self.elements[self.sel]
        t = el["type"]
        lb = self._group(t)
        name = Adw.EntryRow(title="Layer name", text=el.get("name", ""))

        def renamed(r):
            if r.get_text().strip():
                el["name"] = r.get_text().strip()
            else:
                el.pop("name", None)
            self._changed(refresh_layers=True)
        name.connect("changed", renamed)
        name.set_tooltip_text(f"Leave empty to use “{layer_name({**el, 'name': ''})}”")
        lb.append(name)
        if t == "text":
            entry = Adw.EntryRow(title="Text", text=el.get("text", ""))
            entry.connect("changed", lambda r: (el.__setitem__("text", r.get_text()), self._changed()))
            ins = Gtk.MenuButton(icon_name="list-add-symbolic", tooltip_text="Insert a live value",
                                 valign=Gtk.Align.CENTER, css_classes=["flat"])
            pop = Gtk.Popover()
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            for label, ph in PLACEHOLDERS:
                b = Gtk.Button(label=label, css_classes=["flat"])
                b.connect("clicked", lambda *_, ph=ph: (entry.set_text(entry.get_text() + ph), pop.popdown()))
                box.append(b)
            pop.set_child(box)
            ins.set_popover(pop)
            entry.add_suffix(ins)
            lb.append(entry)
            self._spin(lb, el, "size", "Size", 6, 300, default=20)
            self._choice(lb, el, "weight", "Weight", [("normal", "Regular"), ("bold", "Bold")], "normal")
            self._choice(lb, el, "align", "Align", [("left", "Left"), ("center", "Center"), ("right", "Right")], "left")
            self._color(lb, el, "color", "Color")
            self._spin(lb, el, "letter_spacing", "Letter spacing", -20, 40, 0.5, 1, default=0)
            self._choice(lb, el, "value", "Heat color follows",
                         [(None, "—")] + VALUES, None)
        elif t in ("gauge", "bar"):
            self._choice(lb, el, "value", "Shows", VALUES, "cpu.temp")
            self._spin(lb, el, "min", "Minimum", -1000, 100000, default=0)
            self._spin(lb, el, "max", "Maximum", -1000, 100000, default=100)
            if t == "gauge":
                self._spin(lb, el, "radius", "Radius", 5, 400, default=90)
                self._spin(lb, el, "thickness", "Thickness", 1, 100, default=14)
                self._spin(lb, el, "start", "Start angle", -360, 360, default=135)
                self._spin(lb, el, "sweep", "Sweep", 10, 360, default=270)
                self._switch(lb, el, "glow", "Glowing tip")
                self._switch(lb, el, "show_value", "Show number in the middle")
                if el.get("show_value"):
                    cap = Adw.EntryRow(title="Caption (blank = automatic)", text=el.get("label", ""))

                    def cap_changed(r):
                        if r.get_text():
                            el["label"] = r.get_text()
                        else:
                            el.pop("label", None)
                        self._changed()
                    cap.connect("changed", cap_changed)
                    lb.append(cap)
                    self._color(lb, el, "text_color", "Number color")
            else:
                self._spin(lb, el, "w", "Width", 4, 480, default=200)
                self._spin(lb, el, "h", "Height", 2, 200, default=10)
                self._spin(lb, el, "segments", "Segments (0 = smooth)", 0, 60, default=0)
                if el.get("segments"):
                    self._spin(lb, el, "gap", "Gap between segments", 0, 20, 0.5, 1, default=3)
                    self._spin(lb, el, "warn", "Turns amber above", -1000, 100000, default=75)
                    self._spin(lb, el, "danger", "Turns red above", -1000, 100000, default=90)
            self._color(lb, el, "color", "Color", allow_gradient=True, default="accent")
            self._spin(lb, el, "smoothing", "Smoothing", 0, 0.98, 0.01, 2, default=0.85)
        elif t == "circle":
            self._spin(lb, el, "radius", "Radius", 1, 400, default=50)
            self._switch(lb, el, "fill", "Filled", True)
            self._spin(lb, el, "thickness", "Line thickness", 1, 100, default=4)
            self._color(lb, el, "color", "Color", default="accent")
            dotted = Adw.SwitchRow(title="Dotted", active=bool(el.get("dash")))
            dotted.connect("notify::active", lambda r, _p: (el.__setitem__("dash", [1.5, 7]) if r.get_active()
                                                           else el.pop("dash", None), self._changed()))
            lb.append(dotted)
            self._spin(lb, el, "spin", "Spin (degrees per second)", -360, 360, default=0)
        elif t == "image":
            row = Adw.ActionRow(title="Picture, GIF or video", subtitle=os.path.basename(el.get("src", "")) or "none")
            b = Gtk.Button(label="Choose…", valign=Gtk.Align.CENTER)
            b.connect("clicked", lambda *_: self._pick_image(el))
            row.add_suffix(b)
            lb.append(row)
            self._spin(lb, el, "w", "Width", 4, 2000, default=100)
            self._spin(lb, el, "h", "Height", 4, 2000, default=100)
            self._choice(lb, el, "fit", "Fit", [("contain", "Fit inside"), ("cover", "Fill")], "contain")
        pos = self._group("Position & look")
        self._spin(pos, el, "x", "X", -500, 1000)
        self._spin(pos, el, "y", "Y", -500, 1000)
        self._spin(pos, el, "opacity", "Opacity", 0, 1, 0.05, 2, default=1)
        self._choice(pos, el, "visible_if", "Hide when missing", [(None, "Always show")] + VALUES, None)
        pulse = Adw.SwitchRow(title="Pulse", subtitle="Gently breathes in and out", active="pulse" in el)
        pulse.connect("notify::active", lambda r, _p: (el.__setitem__("pulse", {"speed": 0.6, "amount": 0.5})
                                                        if r.get_active() else el.pop("pulse", None), self._changed()))
        pos.append(pulse)

    def _theme_props(self):
        d = self.theme.data
        lb = self._group("Theme")
        name = Adw.EntryRow(title="Name", text=d.get("name", ""))
        name.connect("changed", lambda r: (d.__setitem__("name", r.get_text()), self._changed()))
        lb.append(name)
        author = Adw.EntryRow(title="Author", text=d.get("author", ""))
        author.connect("changed", lambda r: (d.__setitem__("author", r.get_text()), self._changed()))
        lb.append(author)
        self._color(lb, d, "accent", "Accent color", default="accent")
        bg = d.setdefault("background", {})
        lb2 = self._group("Background")
        self._color(lb2, bg, "color", "Color", default="#09090d")
        glow_on = Adw.SwitchRow(title="Moving glow", subtitle="Soft light that drifts slowly", active="glow" in bg)
        glow_on.connect("notify::active", lambda r, _p: (bg.__setitem__("glow", {"color": "accent", "strength": 0.25, "speed": 0.25})
                                                          if r.get_active() else bg.pop("glow", None), self._changed(), self._show_props()))
        lb2.append(glow_on)
        if "glow" in bg:
            self._spin(lb2, bg["glow"], "strength", "Glow strength", 0, 1, 0.01, 2, default=0.25)
            self._spin(lb2, bg["glow"], "speed", "Glow speed", 0, 3, 0.05, 2, default=0.25)
        row = Adw.ActionRow(title="Picture, GIF or video", subtitle=os.path.basename(bg.get("image", "")) or "none")
        b = Gtk.Button(label="Choose…", valign=Gtk.Align.CENTER)
        b.connect("clicked", lambda *_: self._pick_image(bg, key="image"))
        row.add_suffix(b)
        if bg.get("image"):
            x = Gtk.Button(icon_name="edit-clear-symbolic", valign=Gtk.Align.CENTER, css_classes=["flat"])
            x.connect("clicked", lambda *_: (bg.pop("image", None), self._changed(), self._show_props()))
            row.add_suffix(x)
        lb2.append(row)
        self.props.append(Gtk.Label(label="GIFs and videos loop on their own. Click an element on the "
                                          "canvas to edit it, drag to move it.",
                                    wrap=True, xalign=0, css_classes=["dim-label"], margin_top=10))

    def _pick_image(self, el, key="src"):
        def done(src):
            dest = copy_into(src, os.path.join(self.theme.folder, "assets"))   # themes carry their own assets
            el[key] = "assets/" + os.path.basename(dest)
            self.renderer.images.clear()
            self._changed(refresh_layers=True)
            self._show_props()
        pick_file(self, "Choose a picture, GIF or video", done, "Pictures, GIFs and videos",
                  mimes=("image/*", "video/*"))

    # ---------- live + export ----------
    def _toggle_live(self, sw, _p):
        """On: the pump shows the theme being edited. Off: back to whatever it showed before."""
        from ..state import Store
        store = Store()                                  # fresh: the main window may have saved since
        if sw.get_active():
            self._save()
            self._before_live = {k: store.screen(self.screen_id).get(k) for k in ("mode", "theme", "source")}
            store.set_screen(self.screen_id, mode="theme", theme=self.theme.id)
        else:
            before = getattr(self, "_before_live", None)
            if not before:
                return
            store.set_screen(self.screen_id, **{k: v for k, v in before.items() if v is not None})
            self._before_live = None
        store.save()
        self.store.data = store.data
        engine.ensure_running()

    def _export(self):
        self._save()
        pick_file(self, "Export theme", lambda path: export_theme(self.theme, path), save_as=f"{self.theme.id}.lxtheme")

    def _close(self, *_):
        if self._save_timer:
            self._save()
        self.stats.stop()
        self.renderer.close()
        return False
