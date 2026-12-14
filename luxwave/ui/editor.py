"""Screen theme editor: drag elements on a live canvas, edit properties, see it on the real screen."""
import copy
import os
import shutil
import time

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, GLib, Gtk  # noqa: E402

from .. import engine  # noqa: E402
from ..sensors import Stats  # noqa: E402
from ..themes import Renderer, export_theme, flat_values, save_theme  # noqa: E402

VALUES = [("cpu.temp", "CPU temperature"), ("cpu.load", "CPU load"), ("gpu.temp", "GPU temperature"),
          ("gpu.load", "GPU load"), ("ram.used", "Memory used")]
PLACEHOLDERS = [("Time", "{time:%H:%M}"), ("Date", "{date:%A %d %B}"), ("CPU temp", "{cpu.temp:.0f}°"),
                ("CPU load", "{cpu.load:.0f}%"), ("GPU temp", "{gpu.temp:.0f}°"), ("GPU load", "{gpu.load:.0f}%"),
                ("GPU name", "{gpu.name}"), ("Memory", "{ram.used:.0f}%")]
COLOR_MODES = [("accent", "Lighting color"), ("temperature", "Heat (cool → hot)"),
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
ICONS = {"text": "format-text-bold-symbolic", "gauge": "speedometer-symbolic", "bar": "view-continuous-symbolic",
         "circle": "media-record-symbolic", "image": "image-x-generic-symbolic"}


def _hex(rgba):
    return "#{:02x}{:02x}{:02x}".format(*(round(c * 255) for c in (rgba.red, rgba.green, rgba.blue)))


def _rgba(h):
    c = Gdk.RGBA()
    c.parse(h[:7] if h and h.startswith("#") else "#ffffff")
    return c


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
        self._building = False

        tv = Adw.ToolbarView()
        hb = Adw.HeaderBar()
        live = Gtk.Box(spacing=8)
        live.append(Gtk.Label(label="Show on AIO screen"))
        self.live = Gtk.Switch(valign=Gtk.Align.CENTER)
        self.live.connect("notify::active", self._toggle_live)
        live.append(self.live)
        hb.pack_start(live)
        exp = Gtk.Button(label="Export…", tooltip_text="Save a shareable .lxtheme file")
        exp.connect("clicked", lambda *_: self._export())
        hb.pack_end(exp)
        tv.add_top_bar(hb)

        body = Gtk.Box()
        # layers
        left = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, width_request=250,
                       margin_top=12, margin_bottom=12, margin_start=12)
        add = Gtk.MenuButton(label="Add element", css_classes=["suggested-action", "pill"])
        menu = Gio.Menu()
        for kind in NEW:
            menu.append(KIND_NAMES[kind], f"editor.add::{kind}")
        add.set_menu_model(menu)
        act = Gio.SimpleAction.new("add", GLib.VariantType.new("s"))
        act.connect("activate", lambda _a, v: self._add(v.get_string()))
        grp = Gio.SimpleActionGroup()
        grp.add_action(act)
        self.insert_action_group("editor", grp)
        left.append(add)
        bgb = Gtk.Button(label="Background…", css_classes=["pill"],
                         tooltip_text="Background color, picture, GIF or video")
        bgb.connect("clicked", lambda *_: self._select(None))
        left.append(bgb)
        self.layers = Gtk.ListBox(css_classes=["boxed-list"])
        self.layers.connect("row-selected", self._layer_selected)
        left.append(Gtk.ScrolledWindow(child=self.layers, vexpand=True))
        tools = Gtk.Box(spacing=6, halign=Gtk.Align.CENTER)
        for icon, tip, fn in (("go-up-symbolic", "Bring forward", lambda: self._move(1)),
                              ("go-down-symbolic", "Send backward", lambda: self._move(-1)),
                              ("edit-copy-symbolic", "Duplicate", self._dup),
                              ("user-trash-symbolic", "Delete", self._delete)):
            b = Gtk.Button(icon_name=icon, tooltip_text=tip, css_classes=["circular"])
            b.connect("clicked", lambda *_, fn=fn: fn())
            tools.append(b)
        left.append(tools)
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
        drag.connect("drag-end", lambda *_: self._schedule_save())
        self.canvas.add_controller(drag)
        body.append(self.canvas)

        # properties
        self.props = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10,
                             margin_top=12, margin_bottom=12, margin_end=12, margin_start=6)
        sc = Gtk.ScrolledWindow(child=self.props, width_request=340, hscrollbar_policy=Gtk.PolicyType.NEVER)
        body.append(sc)
        tv.set_content(body)
        self.set_content(tv)
        self.connect("close-request", self._close)
        self._refresh_layers()
        self._show_props()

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
        return False

    def _changed(self, refresh_layers=False):
        self._schedule_save()
        if refresh_layers:
            self._refresh_layers()

    # ---------- canvas ----------
    def _geom(self, w, h):
        design = float(self.theme.data.get("size") or 480)
        side = min(w, h) - 40
        return (w - side) / 2, (h - side) / 2, side, side / design

    def _draw(self, _a, cr, w, h):
        ox, oy, side, k = self._geom(w, h)
        cr.set_source_rgb(0.05, 0.05, 0.07)
        cr.paint()
        cr.save()
        cr.translate(ox, oy)
        cr.rectangle(0, 0, side, side)
        cr.clip()
        self.renderer.draw(cr, side, flat_values(self.stats.values), time.monotonic())
        cr.restore()
        if self.sel is not None and self.sel in self.renderer.boxes:
            x, y, bw, bh = self.renderer.boxes[self.sel]
            cr.set_source_rgba(1, 1, 1, 0.9)
            cr.set_line_width(1.5)
            cr.set_dash([5, 4])
            cr.rectangle(ox + x * k - 4, oy + y * k - 4, bw * k + 8, bh * k + 8)
            cr.stroke()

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
        self._select(self._hit(x, y))

    def _drag_begin(self, _g, x, y):
        i = self._hit(x, y)
        if i is not None:
            self._select(i)
            el = self.elements[i]
            self._drag_origin = (float(el.get("x", 0)), float(el.get("y", 0)))
        else:
            self._drag_origin = None

    def _drag_update(self, _g, dx, dy):
        if self._drag_origin is None or self.sel is None:
            return
        _, _, _, k = self._geom(self.canvas.get_width(), self.canvas.get_height())
        el = self.elements[self.sel]
        el["x"] = round(self._drag_origin[0] + dx / k)
        el["y"] = round(self._drag_origin[1] + dy / k)
        self._sync_xy()

    # ---------- layers ----------
    def _label(self, el):
        if el["type"] == "text":
            return el.get("text", "")[:28] or "Text"
        if el["type"] in ("gauge", "bar"):
            return dict(VALUES).get(el.get("value"), el.get("value", ""))
        if el["type"] == "image":
            return os.path.basename(el.get("src", "")) or "Image"
        return el["type"].capitalize()

    def _refresh_layers(self):
        self._building = True
        self.layers.remove_all()
        for i in reversed(range(len(self.elements))):           # top of list = drawn last = on top
            el = self.elements[i]
            row = Adw.ActionRow(title=self._label(el), subtitle=el["type"].capitalize())
            row.add_prefix(Gtk.Image(icon_name=ICONS.get(el["type"], "applications-graphics-symbolic")))
            row.index = i
            self.layers.append(row)
            if i == self.sel:
                self.layers.select_row(row)
        self._building = False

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
        elif spec in ("accent", "temperature"):
            cur = spec
        else:
            cur = "custom"
        row = Adw.ComboRow(title=title, model=Gtk.StringList.new([m[1] for m in modes]))
        row.set_selected([m[0] for m in modes].index(cur))
        btn = Gtk.ColorDialogButton(dialog=Gtk.ColorDialog(with_alpha=False), valign=Gtk.Align.CENTER)
        btn.set_rgba(_rgba(spec if isinstance(spec, str) else "#ffffff"))
        btn.set_visible(cur == "custom")
        row.add_suffix(btn)

        def mode_changed(r, _p):
            m = modes[r.get_selected()][0]
            btn.set_visible(m == "custom")
            el[key] = ({"from": "accent", "to": "temperature"} if m == "gradient"
                       else _hex(btn.get_rgba()) if m == "custom" else m)
            self._changed()
        row.connect("notify::selected", mode_changed)
        btn.connect("notify::rgba", lambda b, _p: (el.__setitem__(key, _hex(b.get_rgba())), self._changed()))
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
            self._color(lb, el, "color", "Color", allow_gradient=True, default="accent")
            self._spin(lb, el, "smoothing", "Smoothing", 0, 0.98, 0.01, 2, default=0.85)
        elif t == "circle":
            self._spin(lb, el, "radius", "Radius", 1, 400, default=50)
            self._switch(lb, el, "fill", "Filled", True)
            self._spin(lb, el, "thickness", "Line thickness", 1, 100, default=4)
            self._color(lb, el, "color", "Color", default="accent")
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
        filt = Gtk.FileFilter(name="Pictures, GIFs and videos")
        filt.add_mime_type("image/*")
        filt.add_mime_type("video/*")
        filters = Gio.ListStore.new(Gtk.FileFilter)
        filters.append(filt)
        dlg = Gtk.FileDialog(title="Choose a picture, GIF or video", filters=filters, default_filter=filt)

        def done(d, res):
            try:
                src = d.open_finish(res).get_path()
            except GLib.Error:
                return
            assets = os.path.join(self.theme.folder, "assets")
            os.makedirs(assets, exist_ok=True)
            dest = os.path.join(assets, os.path.basename(src))
            if os.path.abspath(src) != os.path.abspath(dest):
                shutil.copyfile(src, dest)                      # themes carry their own assets
            el[key] = "assets/" + os.path.basename(src)
            self.renderer.images.clear()
            self._changed(refresh_layers=True)
            self._show_props()
        dlg.open(self, None, done)

    # ---------- live + export ----------
    def _toggle_live(self, sw, _p):
        if sw.get_active():
            self._save()
            self.store.set_screen(self.screen_id, mode="theme", theme=self.theme.id)
            self.store.save()
            engine.ensure_running()

    def _export(self):
        dlg = Gtk.FileDialog(title="Export theme", initial_name=f"{self.theme.id}.lxtheme")

        def done(d, res):
            try:
                path = d.save_finish(res).get_path()
            except GLib.Error:
                return
            self._save()
            export_theme(self.theme, path)
        dlg.save(self, None, done)

    def _close(self, *_):
        if self._save_timer:
            self._save()
        self.stats.stop()
        self.renderer.close()
        return False
