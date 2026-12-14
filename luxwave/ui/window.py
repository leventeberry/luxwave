"""LuxWave main window (GTK4 + libadwaita)."""
import os
import shutil
import subprocess
import sys
import threading
import time

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
gi.require_version("Gdk", "4.0")
from gi.repository import Adw, Gdk, Gio, GLib, Gtk  # noqa: E402

from .. import APP_ID, APP_NAME, DONATE_URL, REPO, VERSION, report  # noqa: E402
from ..detect import scan, start_bridge  # noqa: E402
from ..drivers.base import EFFECTS, hex_to_rgb  # noqa: E402
from ..state import Store  # noqa: E402
from .. import engine  # noqa: E402
from . import preview, widgets  # noqa: E402
from .util import copy_into, hex_rgba, paint, pick_file, rgba_hex  # noqa: E402

HERE = os.path.dirname(__file__)
ROOT = os.path.dirname(os.path.dirname(HERE))
PRESETS = ["#ff0000", "#ff5a00", "#ffc800", "#00ff00", "#00ffc8", "#00b4ff", "#0000ff", "#8c00ff", "#ff00c8", "#ffffff"]
UNIT = os.path.expanduser("~/.config/systemd/user/luxwave.service")
ALL = "__all__"
COOLING = "__cooling__"
MODE_LABELS = {"motherboard": "Motherboard (default)", "quiet": "Quiet", "balanced": "Balanced",
               "performance": "Performance", "custom": "Custom", "fixed": "Fixed speed"}
SOURCE_LABELS = {"cpu": "CPU temperature", "gpu": "GPU temperature", "liquid": "Coolant temperature"}


class Preview(Gtk.DrawingArea):
    """Animated effect swatch. getter() -> (effect, colors_rgb, speed, brightness)."""

    def __init__(self, getter, height, radius=14):
        super().__init__(content_height=height, hexpand=True)
        self.getter, self.radius = getter, radius
        self.set_draw_func(self._draw)
        self.add_tick_callback(lambda *_: (self.queue_draw(), True)[1])

    def _draw(self, _area, cr, w, h):
        effect, colors, speed, bri = self.getter()
        preview.draw(cr, w, h, time.monotonic(), effect, colors, speed, bri, self.radius)


class _PageSlot:
    """Where a page goes. Older page builders hand over an Adw.ToolbarView; only its content is shown."""

    def __init__(self, win):
        self.win, self.child = win, None

    def set_child(self, widget):
        if isinstance(widget, Adw.ToolbarView):
            inner = widget.get_content()
            widget.set_content(None)
            widget = inner
        self.child = widget
        self.win._present(widget)

    def get_child(self):
        return self.child

    def set_title(self, title):
        self.win._set_crumb(title)


NAV = [("console", "Console", "◉"), (ALL, "Lighting", "◐"), (COOLING, "Fans & pump", "❖"),
       ("screen", "AIO screen", "▣")]


class Window(Adw.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title=APP_NAME, default_width=1440, default_height=900)
        self.store = Store()
        engine.ensure_running()          # the engine owns the hardware; this window only edits settings
        self._errors_seen = {}
        GLib.timeout_add(1500, self._poll_engine)
        self.devices, self.unsupported, self.board = [], [], {}
        self.native, self.bridged, self.bridge, self.bridge_state = [], [], None, "loading"
        self.lights, self.shown_unsupported = [], []
        self.current = "console"
        self._building = False
        self._page_n = 0
        self.css = Gtk.CssProvider()
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), self.css,
                                                  Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 1)
        self.content_page = _PageSlot(self)
        self._actions()

        # backdrop (dot grid + drifting glow) under everything
        self.backdrop = widgets.Backdrop(self._accent_rgb())
        overlay = Gtk.Overlay()
        overlay.set_child(self.backdrop)
        body = Gtk.Box(css_classes=["backdrop-host"])
        overlay.add_overlay(body)
        self.toasts = Adw.ToastOverlay(child=overlay)
        self.set_content(self.toasts)

        self.rail = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, css_classes=["rail"], hexpand=False)
        self.rail.set_size_request(250, -1)
        body.append(self.rail)
        main = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, hexpand=True)
        body.append(main)
        main.append(self._build_topbar())
        self.stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE, transition_duration=220,
                               hexpand=True, vexpand=True)
        main.append(self.stack)

        self.rescan()
        threading.Thread(target=self._load_bridge, daemon=True).start()
        self.connect("close-request", self._on_close)
        if self._other_openrgb():
            self.toast("OpenRGB is running — close it so both apps don't fight over the lights.")

    @staticmethod
    def _other_openrgb():
        """An OpenRGB the user started (not LuxWave's own private server)?"""
        if not shutil.which("pgrep"):
            return False
        out = subprocess.run(["pgrep", "-a", "-x", "openrgb"], capture_output=True, text=True).stdout
        return any("luxwave" not in line for line in out.splitlines() if line.strip())

    # ---------- frame: actions, rail, top bar ----------
    def _actions(self):
        for name, cb in (("rescan", lambda *_: (engine.send_command(rescan=True), self.rescan())),
                         ("about", lambda *_: self.about()), ("help", lambda *_: self.help()),
                         ("donate", lambda *_: self.donate())):
            a = Gio.SimpleAction.new(name, None)
            a.connect("activate", cb)
            self.add_action(a)
        auto = Gio.SimpleAction.new_stateful("autostart", None, GLib.Variant.new_boolean(os.path.exists(UNIT)))
        auto.connect("change-state", self.toggle_autostart)
        self.add_action(auto)

    def _build_topbar(self):
        bar = Gtk.Box(spacing=10, css_classes=["topbar"])
        self.crumb = Gtk.Label(css_classes=["crumb"], use_markup=True, xalign=0)
        bar.append(self.crumb)
        self.chips = Gtk.Box(spacing=8, margin_start=14)
        bar.append(self.chips)
        bar.append(Gtk.Box(hexpand=True))
        self.page_actions = Gtk.Box(spacing=8)
        bar.append(self.page_actions)
        menu = Gio.Menu()
        menu.append("Rescan hardware", "win.rescan")
        menu.append("Start LuxWave at login", "win.autostart")
        menu.append("Get help", "win.help")
        menu.append("Support LuxWave ♥", "win.donate")
        menu.append("About", "win.about")
        bar.append(Gtk.MenuButton(icon_name="open-menu-symbolic", menu_model=menu, css_classes=["flat"],
                                  valign=Gtk.Align.CENTER, tooltip_text="Menu"))
        bar.append(Gtk.WindowControls(side=Gtk.PackType.END, valign=Gtk.Align.CENTER))
        handle = Gtk.WindowHandle(child=bar)
        return handle

    def _set_crumb(self, title):
        from gi.repository import GLib as _G
        here = _G.markup_escape_text(title or "")
        self.crumb.set_markup(f"Console  /  <span foreground='#e9ecf3'>{here}</span>" if self.current != "console"
                              else "<span foreground='#e9ecf3'>Console</span>")

    def _set_actions(self, *buttons):
        while (c := self.page_actions.get_first_child()) is not None:
            self.page_actions.remove(c)
        for b in buttons:
            self.page_actions.append(b)

    def _button(self, label, cb, primary=False, tooltip=None):
        b = Gtk.Button(label=label, css_classes=["lux"] + (["primary"] if primary else []), valign=Gtk.Align.CENTER)
        if tooltip:
            b.set_tooltip_text(tooltip)
        b.connect("clicked", lambda *_: cb())
        return b

    def _refresh_chips(self):
        """Top bar: system status and live readings."""
        while (c := self.chips.get_first_child()) is not None:
            self.chips.remove(c)
        status = engine.read_status()
        errs = status.get("errors", {})
        self.chips.append(widgets.chip("all systems normal" if not errs else f"{len(errs)} warning"
                                       + ("s" if len(errs) > 1 else ""), "ok" if not errs else "warn"))
        v = dict(self._screen_stats().values)
        hw = status.get("sensors", {})
        items = [("CPU", v.get("cpu_temp"), "°"), ("GPU", v.get("gpu_temp"), "°"), ("LIQUID", hw.get("liquid.temp"), "°"),
                 ("PUMP", hw.get("pump.rpm"), " rpm"), ("FANS", hw.get("fan1.rpm"), " rpm")]
        for name, val, unit in items:
            if isinstance(val, (int, float)) and val:
                num = f"{val:.1f}" if name == "LIQUID" else f"{val:,.0f}"
                self.chips.append(widgets.chip(f"{name} <b>{num}</b>{unit}"))

    # rail: where everything lives
    def _nav_button(self, key, title, glyph=None, sub=None, getter=None, tag=None):
        inner = Gtk.Box(spacing=11)
        if getter:
            dot = Preview(getter, 12, radius=6)
            dot.set_size_request(12, 12)
            dot.set_hexpand(False)
            dot.set_valign(Gtk.Align.CENTER)
            inner.append(dot)
        else:
            inner.append(Gtk.Label(label=glyph or "•", css_classes=["dim"], width_chars=2))
        txt = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, hexpand=True)
        txt.append(Gtk.Label(label=title, xalign=0, ellipsize=3, max_width_chars=20))
        if sub:
            txt.append(Gtk.Label(label=sub, xalign=0, ellipsize=3, max_width_chars=20, css_classes=["sub"]))
        inner.append(txt)
        if tag:
            inner.append(Gtk.Label(label=tag[0], css_classes=["tag"] + tag[1:], valign=Gtk.Align.CENTER))
        b = Gtk.Button(child=inner, css_classes=["nav-item"] + (["on"] if key == self.current else []))
        b.key = key
        b.connect("clicked", lambda *_: self._select(key))
        return b

    def _build_rail(self):
        while (c := self.rail.get_first_child()) is not None:
            self.rail.remove(c)
        logo = Gtk.Box(spacing=10, css_classes=["logo"])
        logo.append(Gtk.Box(css_classes=["logo-mark"], valign=Gtk.Align.CENTER))
        logo.append(Gtk.Label(label=APP_NAME))
        self.rail.append(logo)
        self._nav_buttons = []
        has_screen = any(not d.lighting for d in self.devices)
        has_cooling = any(d.cooling for d in self.devices)
        for key, title, glyph in NAV:
            if (key == COOLING and not has_cooling) or (key == "screen" and not has_screen):
                continue
            b = self._nav_button(key, title, glyph)
            self._nav_buttons.append(b)
            self.rail.append(b)
        scroll_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.rail.append(Gtk.ScrolledWindow(child=scroll_box, vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER,
                                            propagate_natural_width=False))
        scroll_box.append(Gtk.Label(label=f"DEVICES · {len(self.lights)}", xalign=0, css_classes=["rail-section"]))
        for d in self.lights:
            if self.store.is_custom(d.id):
                tag = ["own look", "custom"]
            else:
                tag = None if d.status == "verified" else ["beta", "experimental"]
            b = self._nav_button(d.id, self._label(d), getter=self._getter(d), tag=tag)
            self._nav_buttons.append(b)
            scroll_box.append(b)
        if self.bridge_state == "loading":
            spin = Gtk.Box(spacing=10, margin_start=12, margin_top=8)
            spin.append(Gtk.Spinner(spinning=True))
            spin.append(Gtk.Label(label="Finding keyboards, mice, RAM…", css_classes=["dim"]))
            scroll_box.append(spin)
        if self.shown_unsupported:
            scroll_box.append(Gtk.Label(label="NOT SUPPORTED YET", xalign=0, css_classes=["rail-section"]))
            for i, u in enumerate(self.shown_unsupported):
                name = u.openrgb_name or f"{u.usb.manufacturer} {u.usb.product}".strip() or u.usb.ids
                b = self._nav_button(f"unsupported:{i}", name, "?", sub=u.usb.ids)
                self._nav_buttons.append(b)
                scroll_box.append(b)

    def _load_bridge(self):
        try:
            self.bridge, bridged = start_bridge(self.native, spawn=False)
            GLib.idle_add(self._bridge_ready, bridged, None)
        except Exception as e:
            GLib.idle_add(self._bridge_ready, [], str(e))

    def _bridge_ready(self, bridged, err):
        self.bridged = bridged
        self.bridge_state = "error" if err else "ready"
        if err:
            self.toast(f"OpenRGB devices unavailable: {err}")
        self.rescan(native=False)
        return False

    def _on_close(self, *_):
        self.shutdown()
        return False

    def shutdown(self):
        if getattr(self, "_stats", None):
            self._stats.stop()
        if self.bridge:
            self.bridge.stop()
            self.bridge = None

    def rescan(self, native=True):
        if native:
            self.native, self.unsupported, self.board = scan()
        claimed = {d.vidpid for d in self.bridged if d.vidpid}
        self.devices = self.native + self.bridged
        self.lights = [d for d in self.devices if d.lighting]
        self.shown_unsupported = [u for u in self.unsupported if u.usb.ids not in claimed]
        seen = {}
        for d in self.devices:
            self.store.load_options(d)
            seen[d.name] = seen.get(d.name, 0) + 1
            d.default_label = d.name
        idx = {}
        for d in self.devices:
            if seen[d.name] > 1:
                idx[d.name] = idx.get(d.name, 0) + 1
                d.default_label = f"{d.name} {idx[d.name]}"
        self._build_rail()
        self._refresh_chips()
        self._select(self.current)

    # ---------- navigation ----------
    def _select(self, key):
        """Open a page: console, lighting (ALL), cooling, screen, a device id, or unsupported:<i>."""
        if key == "screen":
            screens = [d for d in self.devices if not d.lighting]
            key = screens[0].id if screens else "console"
        if key not in ("console", ALL, COOLING) and not key.startswith("unsupported:") and self._device(key) is None:
            key = "console"
        self.current = key
        for b in getattr(self, "_nav_buttons", []):
            on = b.key == key or (b.key == "screen" and self._device(key) is not None and not self._device(key).lighting)
            (b.add_css_class if on else b.remove_css_class)("on")
        self._set_actions()
        if key == "console":
            self._show_console()
        elif key.startswith("unsupported:"):
            self._show_unsupported(self.shown_unsupported[int(key.split(":")[1])])
        elif key == COOLING:
            self._show_cooling()
        else:
            dev = None if key == ALL else self._device(key)
            if dev is not None and not dev.lighting:
                self._show_screen(dev)
            else:
                self._show_lighting(dev)

    def _present(self, widget):
        """Show a page with a short slide-up entrance."""
        self._page_n += 1
        self.content_page.child = widget
        name = f"p{self._page_n}"
        widget.add_css_class("page")
        self.stack.add_named(widget, name)
        old = self.stack.get_visible_child()
        self.stack.set_visible_child_name(name)
        if old is not None and old is not widget:
            GLib.timeout_add(400, lambda: (old.get_parent() is self.stack and self.stack.remove(old), False)[1])

    def _page(self, *children, scroll=True):
        """A page body with the standard margins."""
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin_top=26, margin_bottom=30,
                      margin_start=40, margin_end=40)
        for c in children:
            box.append(c)
        return Gtk.ScrolledWindow(child=box, vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER) if scroll else box

    # ---------- console ----------
    def _console_nodes(self):
        sensors = engine.read_status().get("sensors", {})
        nodes = []
        for d in self.devices:
            if not d.lighting:
                sc = self.store.screen(d.id)
                nodes.append({"id": d.id, "title": self._label(d), "colors": None,
                              "sub": f"theme · {sc.get('theme')}" if sc.get("mode") == "theme" else sc.get("mode", "logo")})
                continue
            st = self.store.state_for(d.id)
            eff = d.pick_effect(st.effect)
            rainbow = not EFFECTS.get(eff, ("", True))[1] or eff in d.preset_colors
            extra = ""
            if d.cooling:
                rpm = [sensors.get(s) for _l, _k, s in d.cooling.values() if sensors.get(s)]
                extra = f" · {rpm[0]:,} rpm" if rpm else ""
            nodes.append({"id": d.id, "title": self._label(d), "sub": f"{EFFECTS[eff][0].lower()}{extra}",
                          "colors": None if rainbow else [tuple(c / 255 for c in rgb) for rgb in st.rgb()]})
        return nodes

    def _show_console(self):
        st = self.store.state_for(None)
        self._update_accent(st)
        custom = [d for d in self.lights if self.store.is_custom(d.id)]
        eff = EFFECTS.get(st.effect, (st.effect,))[0]
        acc = "#%02x%02x%02x" % tuple(round(c * 255) for c in self._accent_rgb())
        head = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        tag = widgets.chip(f"{len(self.lights)} lights / {1 + len(custom)} look{'s' if custom else ''}", "accent")
        tag.set_halign(Gtk.Align.START)
        head.append(tag)
        title = Gtk.Label(xalign=0, css_classes=["headline"], use_markup=True, margin_top=6)
        title.set_markup("Every light, <span font_family='serif' style='italic' weight='normal' "
                         f"foreground='{acc}'>in sync.</span>" if not custom else
                         f"Your setup, <span font_family='serif' style='italic' weight='normal' foreground='{acc}'>"
                         "your way.</span>")
        head.append(title)
        what = f"{eff} across {len(self.lights) - len(custom)} lights"
        if custom:
            what += f" · {len(custom)} with their own look"
        head.append(Gtk.Label(label=what + ". Click a device to open it.", xalign=0, css_classes=["lede"]))
        self.graph = widgets.NodeGraph(self._select, self._accent_rgb())
        self.graph.nodes = self._console_nodes()
        board = self.board.get("name") or "Your PC"
        self.graph.core = {"title": board.split("(")[-1].rstrip(")") if "(" in board else board, "sub": ""}
        self._console_core()
        self._set_actions(self._button("Identify all", lambda: self.identify(self.lights)),
                          self._button("✦ Sync all", self._sync_all, primary=True,
                                       tooltip="Give every device the All devices look again"))
        page = self._page(head, self.graph, self._look_dock(), scroll=False)
        self._present(page)
        self._set_crumb("Console")

    def _console_core(self):
        """The PC card: what's connected and live temperatures."""
        hw = engine.read_status().get("sensors", {})
        ports = sum(1 for k, v in hw.items() if k.startswith("fan") and v)
        v = self._screen_stats().values
        bits = [f"{len(self.lights)} lights"] + ([f"{ports} fan ports"] if ports else []) + \
               (["pump"] if "pump.rpm" in hw else [])
        temps = [f"CPU {v['cpu_temp']:.0f}°" if v.get("cpu_temp") else "",
                 f"LIQUID {hw['liquid.temp']:.1f}°" if hw.get("liquid.temp") else ""]
        self.graph.core["sub"] = " · ".join(bits)
        self.graph.core["live"] = "  ".join(t for t in temps if t)

    def _sync_all(self):
        st = self.store.state_for(None)
        self._change(None, colors=list(st.colors))
        self.toast("Every light follows the All devices look again.")

    def _look_dock(self):
        """Quick look controls for everything, at the bottom of the console."""
        dock = Gtk.Box(spacing=14, css_classes=["glass", "dock"])
        dock.append(Gtk.Label(label="LOOK", css_classes=["section-title"], margin_top=0, valign=Gtk.Align.CENTER))
        st = self.store.state_for(None)
        common = [e for e in EFFECTS if self.lights and all(e in d.effects for d in self.lights)] or ["static", "off"]
        group = None
        for e in common[:6]:
            tile = Gtk.ToggleButton(css_classes=["effect-tile"], active=(e == st.effect))
            if group:
                tile.set_group(group)
            group = group or tile
            inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            pv = Preview(lambda e=e: (e, self.store.state_for(None).rgb(), self.store.state_for(None).speed, 100),
                         44, radius=10)
            pv.set_size_request(110, 44)
            inner.append(pv)
            inner.append(Gtk.Label(label=EFFECTS[e][0]))
            tile.set_child(inner)
            tile.connect("toggled", lambda b, e=e: b.get_active() and self._change(None, effect=e))
            dock.append(tile)
        dock.append(Gtk.Box(hexpand=True))
        for h in PRESETS:
            b = Gtk.Button(css_classes=["swatch"], tooltip_text=h, valign=Gtk.Align.CENTER)
            paint(b, h)
            b.connect("clicked", lambda *_, h=h: self._set_color(None, 0, h, rebuild=True))
            dock.append(b)
        return dock

    def _label(self, d):
        return self.store.label(d.id, getattr(d, "default_label", d.name))

    def _device(self, key):
        return next((d for d in self.devices if d.id == key), None)

    def _getter(self, device):
        def get():
            st = self.store.state_for(device.id if device else None)
            effect = device.pick_effect(st.effect) if device else st.effect
            colors = None if device and effect in device.preset_colors else st.rgb()
            look = device.previews.get(effect, effect) if device else effect
            return look, colors, st.speed, st.brightness
        return get

    # ---------- lighting page ----------
    def _targets(self, device):
        """All devices page -> devices following the shared look; device page -> that device."""
        if device is None:
            return list(self.lights)
        return [device]

    def _show_lighting(self, device):
        self._building = True
        key = device.id if device else None
        st = self.store.state_for(key)
        targets = self._targets(device)
        if device is None:
            # only effects EVERY device can do; device-only effects live on that device's page
            effects = [e for e in EFFECTS if all(e in d.effects for d in self.lights)] or ["static", "off"]
            soon = []
        else:
            effects = [e for e in EFFECTS if e in device.effects]
            soon = [e for e in device.planned if e not in device.effects]
        max_colors = max([d.max_colors for d in (targets or self.lights)] or [1])

        tv = Adw.ToolbarView()
        tv.add_top_bar(Adw.HeaderBar(show_title=False))
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8,
                        margin_top=8, margin_bottom=28, margin_start=28, margin_end=28)

        # hero
        hero = Preview(self._getter(device), 150, radius=22)
        outer.append(hero)
        head = Gtk.Box(spacing=12, margin_top=10)
        tbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, hexpand=True)
        title = self._label(device) if device else "All devices"
        tbox.append(Gtk.Label(label=title, xalign=0, css_classes=["hero-title"]))
        if device:
            sub = device.describe()
        else:
            sub = "Effects every device can do. Each device's page has its own extra effects."
        tbox.append(Gtk.Label(label=sub, xalign=0, wrap=True, css_classes=["hero-sub"]))
        head.append(tbox)
        if device:              # on All devices everything would flash: nothing to identify
            ident = Gtk.Button(label="Identify", css_classes=["pill"], valign=Gtk.Align.CENTER,
                               tooltip_text="Flash white for 2 seconds so you can see which lights this is")
            ident.connect("clicked", lambda *_: self.identify([device]))
            head.append(ident)
        outer.append(head)

        # who follows what
        if device and self.store.is_custom(device.id):
            bar = Adw.Banner(title="This device has its own look", button_label="Use All devices look",
                             revealed=True)
            bar.connect("button-clicked", lambda *_: self._follow_all(device))
            outer.append(bar)
        elif device:
            outer.append(Gtk.Label(label="Following All devices. Changing something here gives it its own "
                                         "look until you next change All devices.",
                                   xalign=0, wrap=True, css_classes=["dim-label"]))
        else:
            custom = [self._label(d) for d in self.lights if self.store.is_custom(d.id)]
            if custom:
                outer.append(Gtk.Label(label="Has its own look right now: " + ", ".join(custom) +
                                       ". Any change here syncs them back up.",
                                       xalign=0, wrap=True, css_classes=["dim-label"]))

        # effects
        outer.append(Gtk.Label(label="EFFECT", xalign=0, css_classes=["section-title"]))
        flow = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, homogeneous=True,
                           max_children_per_line=6, min_children_per_line=2,
                           column_spacing=10, row_spacing=10)
        group = None
        rank = {e: 0 for e in effects}
        rank.update({e: 2 for e in soon})
        for e in effects + soon:
            label, _, _ = EFFECTS[e]
            btn = Gtk.ToggleButton(css_classes=["effect-tile"], active=(e == st.effect))
            if group:
                btn.set_group(group)
            group = group or btn
            inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            ov = Gtk.Overlay()
            presets = device.preset_colors if device else set()
            look = device.previews.get(e, e) if device else e
            ov.set_child(Preview(lambda e=e, presets=presets, look=look: (look, None if e in presets else self.store.state_for(key).rgb(),
                                              self.store.state_for(key).speed, 100), 54, radius=11))
            pill = None
            if rank[e] == 2:
                pill = Gtk.Label(label="COMING SOON", css_classes=["pill-soon"])
                btn.add_css_class("coming-soon")
                btn.set_sensitive(False)
                btn.set_tooltip_text("Being worked on for this device")
            if pill:
                pill.set_halign(Gtk.Align.CENTER)
                pill.set_valign(Gtk.Align.END)
                pill.set_margin_bottom(5)
                ov.add_overlay(pill)
            inner.append(ov)
            inner.append(Gtk.Label(label=label))
            btn.set_child(inner)
            btn.connect("toggled", lambda b, e=e: b.get_active() and self._change(key, effect=e))
            flow.append(btn)
        outer.append(flow)

        # colors
        uses_colors = EFFECTS.get(st.effect, ("", True, True))[1]
        outer.append(Gtk.Label(label="COLORS" if max_colors > 1 else "COLOR", xalign=0,
                               css_classes=["section-title"]))
        panel = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, css_classes=["card-panel"])
        panel.set_sensitive(uses_colors)
        colors = list(st.colors[:max_colors]) or ["#ff0000"]
        self.slot = min(getattr(self, "slot", 0), len(colors) - 1)
        crow = Gtk.Box(spacing=10)
        for i, h in enumerate(colors):
            b = Gtk.Button(css_classes=["slot"] + (["selected"] if i == self.slot else []),
                           tooltip_text="Click to select · click again to pick any color")
            paint(b, h)
            b.connect("clicked", lambda _b, i=i, h=h: self._slot_clicked(key, i, h))
            crow.append(b)
        if len(colors) < max_colors:
            add = Gtk.Button(icon_name="list-add-symbolic", css_classes=["circular", "flat"],
                             valign=Gtk.Align.CENTER, tooltip_text="Add a color")
            add.connect("clicked", lambda *_: self._add_color(key, colors))
            crow.append(add)
        if len(colors) > 1:
            rm = Gtk.Button(icon_name="user-trash-symbolic", css_classes=["circular", "flat"],
                            valign=Gtk.Align.CENTER, tooltip_text="Remove the selected color")
            rm.connect("clicked", lambda *_: self._remove_color(key, colors))
            crow.append(rm)
        hint = ("Presets fill the selected color. Extra colors alternate across fans."
                if max_colors > 1 else "Pick a preset, or click the color to choose any shade.")
        crow.append(Gtk.Label(label=hint, css_classes=["dim-label"], wrap=True, xalign=0, hexpand=True))
        panel.append(crow)
        prow = Gtk.Box(spacing=8)
        for h in PRESETS:
            b = Gtk.Button(css_classes=["swatch"], tooltip_text=h)
            paint(b, h)
            b.connect("clicked", lambda *_, h=h: self._set_color(key, self.slot, h, rebuild=True))
            prow.append(b)
        panel.append(prow)
        if not uses_colors:
            panel.set_tooltip_text("This effect uses its own colors")
        outer.append(panel)

        # speed / brightness
        outer.append(Gtk.Label(label="FEEL", xalign=0, css_classes=["section-title"]))
        feel = Gtk.ListBox(css_classes=["boxed-list"], selection_mode=Gtk.SelectionMode.NONE)
        feel.append(self._scale_row("Speed", "Slow → fast", 0, 4, 1, st.speed,
                                    lambda v: self._change(key, speed=int(round(v)), rebuild=False)))
        feel.append(self._scale_row("Brightness", "Percent", 5, 100, 5, st.brightness,
                                    lambda v: self._change(key, brightness=int(v), rebuild=False)))
        outer.append(feel)

        # device settings
        if device:
            outer.append(Gtk.Label(label="DEVICE", xalign=0, css_classes=["section-title"]))
            dl = Gtk.ListBox(css_classes=["boxed-list"], selection_mode=Gtk.SelectionMode.NONE)
            name = Adw.EntryRow(title="Name", text=self._label(device),
                                show_apply_button=True)
            name.connect("apply", lambda r: self._rename(device, r.get_text()))
            dl.append(name)
            for s in device.settings:
                if s.kind == "int":
                    row = Adw.SpinRow.new_with_range(s.minimum, s.maximum, 1)
                    row.set_title(s.label)
                    row.set_subtitle(s.help)
                    row.set_value(int(device.options[s.key]))
                    row.connect("notify::value", lambda r, _p, s=s: self._option(device, s.key, int(r.get_value())))
                else:
                    row = Adw.EntryRow(title=s.label, text=str(device.options[s.key]), show_apply_button=True)
                    row.set_tooltip_text(s.help)
                    row.connect("apply", lambda r, s=s: self._option(device, s.key, r.get_text().strip()))
                dl.append(row)
            ids = device.usb.ids if device.usb else device.vidpid
            where = f"USB {ids}" if ids else device.describe()
            info = Adw.ActionRow(title="Hardware", subtitle=f"{device.vendor}  ·  {where}", use_markup=False)
            dl.append(info)
            outer.append(dl)

        clamp = Adw.Clamp(maximum_size=900, child=outer)
        tv.set_content(Gtk.ScrolledWindow(child=clamp, vexpand=True))
        self.content_page.set_child(tv)
        self.content_page.set_title(title)
        self._update_accent(st)
        self._building = False

    def _slot_clicked(self, key, i, h):
        if i != self.slot:
            self.slot = i
            self._rebuild()
            return
        dlg = Gtk.ColorDialog(with_alpha=False, title="Choose a color")

        def done(d, res):
            try:
                rgba = d.choose_rgba_finish(res)
            except GLib.Error:
                return
            self._set_color(key, i, rgba_hex(rgba), rebuild=True)
        dlg.choose_rgba(self, hex_rgba(h), None, done)

    def _add_color(self, key, colors):
        nxt = next((p for p in PRESETS if p not in colors), "#ffffff")
        self.slot = len(colors)
        self._change(key, colors=colors + [nxt], rebuild=False)
        self._rebuild()

    def _remove_color(self, key, colors):
        colors = [c for i, c in enumerate(colors) if i != self.slot]
        self.slot = max(0, self.slot - 1)
        self._change(key, colors=colors, rebuild=False)
        self._rebuild()

    def _scale_row(self, title, subtitle, lo, hi, step, value, cb):
        row = Adw.ActionRow(title=title, subtitle=subtitle)
        sc = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, lo, hi, step)
        sc.set_value(value)
        sc.set_hexpand(True)
        sc.set_size_request(260, -1)
        sc.set_valign(Gtk.Align.CENTER)
        sc.connect("value-changed", lambda s: cb(s.get_value()))
        row.add_suffix(sc)
        return row

    # ---------- screen page ----------
    def _screen_stats(self):
        if getattr(self, "_stats", None) is None:
            from ..sensors import Stats
            self._stats = Stats()
        return self._stats

    def _accent_rgb(self):
        return tuple(c / 255 for c in hex_to_rgb((self.store.data["global"].get("colors") or ["#a000ff"])[0]))

    def _show_screen(self, device):
        from ..themes import Renderer, flat_values, list_themes
        cfg = self.store.screen(device.id)
        mode = cfg.get("mode") or ("media" if cfg.get("source") else "logo")
        tv = Adw.ToolbarView()
        tv.add_top_bar(Adw.HeaderBar(show_title=False))
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10,
                        margin_top=8, margin_bottom=28, margin_start=28, margin_end=28)
        outer.append(Gtk.Label(label=self._label(device), xalign=0, css_classes=["hero-title"]))
        outer.append(Gtk.Label(label="Pick a live theme, show your own picture or video, or keep the default logo. "
                                     "It keeps running after you close this window.",
                               xalign=0, wrap=True, css_classes=["hero-sub"]))

        # mode switcher
        seg = Gtk.Box(css_classes=["linked"], halign=Gtk.Align.START, margin_top=6)
        first = None
        for key, label in (("theme", "Live theme"), ("media", "Picture / GIF / video"), ("logo", "Default logo")):
            b = Gtk.ToggleButton(label=label, active=(key == mode))
            if first:
                b.set_group(first)
            first = first or b
            b.connect("toggled", lambda btn, key=key: btn.get_active() and key != mode and self._set_screen(device, mode=key))
            seg.append(b)
        outer.append(seg)

        if mode == "theme":
            stats = self._screen_stats()
            accent = self._accent_rgb()
            current = cfg.get("theme") or "aurora"
            outer.append(Gtk.Label(label="THEMES", xalign=0, css_classes=["section-title"]))
            flow = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, homogeneous=True,
                               max_children_per_line=4, min_children_per_line=2, column_spacing=14, row_spacing=14)
            for th in list_themes():
                card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6,
                               css_classes=["theme-card"] + (["selected"] if th.id == current else []))
                rend = Renderer(th, accent)
                area = Gtk.DrawingArea(content_width=180, content_height=180)

                def draw(_a, cr, w, h, rend=rend):
                    side = min(w, h)
                    cr.translate((w - side) / 2, (h - side) / 2)
                    rend.draw(cr, side, flat_values(stats.values), time.monotonic())
                area.set_draw_func(draw)
                area.add_tick_callback(lambda a, _c: (a.queue_draw(), True)[1])
                pick = Gtk.Button(child=area, css_classes=["flat", "theme-pick"],
                                  tooltip_text=f"Show {th.name} on the screen")
                pick.connect("clicked", lambda *_, th=th: self._set_screen(device, mode="theme", theme=th.id))
                card.append(pick)
                row = Gtk.Box(spacing=6)
                txt = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, hexpand=True)
                txt.append(Gtk.Label(label=th.name, xalign=0, css_classes=["heading"]))
                txt.append(Gtk.Label(label=("Built-in" if th.builtin else (th.author or "Your theme")),
                                     xalign=0, css_classes=["dim-label", "caption"]))
                row.append(txt)
                ed = Gtk.Button(icon_name="document-edit-symbolic", css_classes=["flat", "circular"],
                                tooltip_text="Edit (built-in themes are copied first)", valign=Gtk.Align.CENTER)
                ed.connect("clicked", lambda *_, th=th: self._edit_theme(device, th))
                row.append(ed)
                if not th.builtin:
                    rm = Gtk.Button(icon_name="user-trash-symbolic", css_classes=["flat", "circular"],
                                    tooltip_text="Delete this theme", valign=Gtk.Align.CENTER)
                    rm.connect("clicked", lambda *_, th=th: self._delete_theme(device, th))
                    row.append(rm)
                card.append(row)
                flow.append(card)
            outer.append(flow)
            btns = Gtk.Box(spacing=10, margin_top=8)
            nb = Gtk.Button(label="New theme", css_classes=["suggested-action", "pill"])
            nb.connect("clicked", lambda *_: self._edit_theme(device, None))
            btns.append(nb)
            ib = Gtk.Button(label="Import theme…", css_classes=["pill"])
            ib.connect("clicked", lambda *_: self._import_theme(device))
            btns.append(ib)
            outer.append(btns)
        elif mode == "media":
            frame = Gtk.Box(halign=Gtk.Align.CENTER, css_classes=["screen-frame"], margin_top=10)
            if cfg["source"] and os.path.exists(cfg["source"]):
                ext = os.path.splitext(cfg["source"])[1].lower()
                if ext in (".gif", ".png", ".jpg", ".jpeg", ".webp", ".bmp"):
                    pic = Gtk.Picture.new_for_filename(cfg["source"])
                else:
                    pic = Gtk.Video.new_for_filename(cfg["source"])
                    pic.set_autoplay(True)
                    pic.set_loop(True)
                pic.set_content_fit(Gtk.ContentFit.COVER)
            else:
                pic = Gtk.Label(label="Nothing chosen yet", css_classes=["dim-label"])
            pic.set_size_request(280, 280)
            frame.append(pic)
            outer.append(frame)
            pick = Gtk.Button(label="Choose image, GIF or video…", css_classes=["suggested-action", "pill"],
                              halign=Gtk.Align.START)
            pick.connect("clicked", lambda *_: self._pick_media(device))
            outer.append(pick)
            outer.append(Gtk.Label(label="Square pictures look best. GIFs and videos loop.",
                                   xalign=0, wrap=True, css_classes=["dim-label"]))
        else:
            outer.append(Gtk.Label(label="The screen shows its built-in logo.", xalign=0,
                                   css_classes=["dim-label"], margin_top=10))

        if mode != "logo":
            outer.append(Gtk.Label(label="SCREEN", xalign=0, css_classes=["section-title"]))
            lb = Gtk.ListBox(css_classes=["boxed-list"], selection_mode=Gtk.SelectionMode.NONE)
            lb.append(self._scale_row("Brightness", "Percent", 10, 100, 5, cfg["brightness"],
                                      lambda v: self._set_screen(device, rebuild=False, brightness=int(v))))
            rot = Adw.ComboRow(title="Rotation", subtitle="If your pump is mounted sideways",
                               model=Gtk.StringList.new(["0°", "90°", "180°", "270°"]))
            rot.set_selected(int(cfg.get("rotation", 0)) // 90 % 4)
            rot.connect("notify::selected", lambda r, _p: self._set_screen(device, rebuild=False,
                                                                           rotation=r.get_selected() * 90))
            lb.append(rot)
            outer.append(lb)

        clamp = Adw.Clamp(maximum_size=980, child=outer)
        tv.set_content(Gtk.ScrolledWindow(child=clamp, vexpand=True))
        self.content_page.set_child(tv)
        self.content_page.set_title(self._label(device))

    def _edit_theme(self, device, th):
        from ..themes import duplicate_theme, new_theme
        from .editor import Editor
        if th is None:
            th = new_theme()
        elif th.builtin:
            th = duplicate_theme(th, f"{th.name} (mine)")
        ed = Editor(self, th, device.id, self.store, self._accent_rgb())
        ed.connect("close-request", lambda *_: (GLib.idle_add(self._rebuild_screen, device), False)[1])
        ed.present()
        self._rebuild_screen(device)

    def _rebuild_screen(self, device):
        if self.current == device.id:
            self._show_screen(device)
        return False

    def _delete_theme(self, device, th):
        from ..themes import delete_theme
        delete_theme(th)
        if self.store.screen(device.id).get("theme") == th.id:
            self.store.set_screen(device.id, theme="aurora")
            self.store.save()
        self._show_screen(device)
        self.toast(f"Deleted theme {th.name}")

    def _import_theme(self, device):
        from ..themes import ThemeError, import_theme

        def done(path):
            try:
                th = import_theme(path)
            except (ThemeError, OSError, ValueError) as e:
                self.toast(f"Couldn't import: {e}")
                return
            self._set_screen(device, mode="theme", theme=th.id)
            self.toast(f"Installed {th.name}")
        pick_file(self, "Import a screen theme", done, f"{APP_NAME} themes (.lxtheme, .zip, theme.json)",
                  patterns=("*.lxtheme", "*.zip", "theme.json"))

    def _pick_media(self, device):
        from ..state import DIR
        pick_file(self, "Choose what to show on the AIO screen",
                  lambda src: self._set_screen(device, mode="media", source=copy_into(src, os.path.join(DIR, "media"))),
                  "Images, GIFs and videos", mimes=("image/*", "video/*"))

    def _set_screen(self, device, rebuild=True, **kw):
        self.store.set_screen(device.id, **kw)
        self.store.save()
        engine.ensure_running()
        if rebuild:
            GLib.idle_add(lambda: (self.rescan(native=False), False)[1])

    # ---------- fans & pump page ----------
    def _cooling_cfg(self, dev, ch):
        return self.store.data.setdefault("cooling", {}).setdefault(dev.id, {}).setdefault(ch, {"mode": "motherboard"})

    def _cooling_channels(self):
        sensors = engine.read_status().get("sensors", {})
        out = []
        for d in [d for d in self.devices if d.cooling]:
            for ch, (label, kind, sensor) in d.cooling.items():
                cfg = self._cooling_cfg(d, ch)
                if kind == "fan" and sensors.get(sensor) == 0 and cfg.get("mode", "motherboard") == "motherboard":
                    continue                                     # nothing plugged into this port
                out.append((d, ch, label, kind, sensor))
        return out

    def _show_cooling(self):
        from .. import cooling
        chans = self._cooling_channels()
        keys = [f"{d.id}/{ch}" for d, ch, *_ in chans]
        if getattr(self, "_cool_sel", None) not in keys:
            self._cool_sel = keys[0] if keys else None
        acc = "#%02x%02x%02x" % tuple(round(c * 255) for c in self._accent_rgb())
        head = Gtk.Label(xalign=0, css_classes=["headline"], use_markup=True)
        head.set_markup("Fans &amp; pump, <span font_family='serif' style='italic' weight='normal' "
                        f"foreground='{acc}'>your curve.</span>")
        tabs = Gtk.Box(spacing=6, margin_top=6)
        group = None
        sensors = engine.read_status().get("sensors", {})
        for (_d, _ch, label, _kind, sensor), key in zip(chans, keys):
            rpm = sensors.get(sensor)
            b = Gtk.ToggleButton(label=f"{label}" + (f"  ·  {rpm:,} rpm" if rpm else ""), css_classes=["tab"],
                                 active=key == self._cool_sel)
            if group:
                b.set_group(group)
            group = group or b
            b.connect("toggled", lambda btn, key=key: btn.get_active() and self._pick_channel(key))
            tabs.append(b)
        if not chans:
            self._present(self._page(head, Gtk.Label(label="No fans or pump LuxWave can control were found.",
                                                     xalign=0, css_classes=["lede"])))
            self._set_crumb("Fans & pump")
            return
        d, ch, label, kind, sensor = chans[keys.index(self._cool_sel)]
        cfg = self._cooling_cfg(d, ch)
        mode = cfg.get("mode", "motherboard")
        floor = cooling.PUMP_FLOOR if kind == "pump" else cooling.FAN_FLOOR

        left = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14, css_classes=["glass"], hexpand=True)
        bar = Gtk.Box(spacing=6)
        group = None
        for m in cooling.MODES:
            b = Gtk.ToggleButton(label=MODE_LABELS[m].replace(" (default)", ""), css_classes=["seg-chip"], active=m == mode)
            if group:
                b.set_group(group)
            group = group or b
            b.connect("toggled", lambda btn, m=m: btn.get_active() and self._cooling_mode(d, ch, kind, m))
            bar.append(b)
        bar.append(Gtk.Box(hexpand=True))
        if mode not in ("motherboard", "fixed"):
            bar.append(Gtk.Label(label="FOLLOWS", css_classes=["section-title"], margin_top=0, valign=Gtk.Align.CENTER))
            srcs = list(SOURCE_LABELS)
            dd = Gtk.DropDown(model=Gtk.StringList.new([SOURCE_LABELS[x] for x in srcs]), valign=Gtk.Align.CENTER)
            dd.set_selected(srcs.index(cfg.get("source", "cpu")))
            dd.connect("notify::selected", lambda w, _p: self._set_cooling(d, ch, source=srcs[w.get_selected()]))
            bar.append(dd)
        left.append(bar)
        self.curve = widgets.CurveEditor(lambda change: self._curve_changed(d, ch, kind, change), self._accent_rgb())
        self.curve.floor, self.curve.emergency = floor, cooling.EMERGENCY_C
        self.curve.disabled = mode == "motherboard"
        self.curve.fixed = int(cfg.get("duty", 60)) if mode == "fixed" else None
        self.curve.points = [tuple(p) for p in cooling.points(kind, cfg)]
        left.append(self.curve)
        left.append(Gtk.Label(label="Drag points to shape the curve · double-click empty space to add a point, "
                                    "a point to remove it · dragging a preset makes it your own (Custom)",
                              xalign=0, wrap=True, css_classes=["dim", "mono"]))

        right = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, css_classes=["glass"])
        right.set_size_request(330, -1)
        right.append(Gtk.Label(label="LIVE", xalign=0, css_classes=["section-title"], margin_top=0))
        self.gauge = widgets.RpmGauge(4000 if kind == "pump" else 2200, self._accent_rgb())
        self.gauge.caption = "RPM"
        right.append(self.gauge)
        grid = Gtk.Grid(column_spacing=10, row_spacing=10, column_homogeneous=True)
        self._cool_tiles = {}
        for i, (key, title) in enumerate((("target", "TARGET"), ("temp", "TEMPERATURE"),
                                          ("floor", "FLOOR"), ("emergency", "FULL SPEED AT"))):
            tile = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, css_classes=["tile"])
            tile.append(Gtk.Label(label=title, xalign=0, css_classes=["section-title"], margin_top=0))
            val = Gtk.Label(xalign=0, css_classes=["big-number"])
            tile.append(val)
            self._cool_tiles[key] = val
            grid.attach(tile, i % 2, i // 2, 1, 1)
        self._cool_tiles["floor"].set_label(f"{floor}%")
        self._cool_tiles["emergency"].set_label(f"{cooling.EMERGENCY_C}°C")
        right.append(grid)
        right.append(Gtk.Label(label="Motherboard control stays the default. LuxWave hands everything back to the "
                                     "motherboard when it stops, and goes to full speed above "
                                     f"{cooling.EMERGENCY_C} °C.", xalign=0, wrap=True, css_classes=["dim"]))
        if "liquid.temp" in sensors:
            self._cool_tiles["liquid"] = Gtk.Label(xalign=0, css_classes=["mono", "dim"])
            right.append(self._cool_tiles["liquid"])
        row = Gtk.Box(spacing=16)
        row.append(left)
        row.append(right)
        self._set_actions(self._button("Hand all back to motherboard", self._cooling_release_all))
        self._present(self._page(head, tabs, row))
        self._set_crumb("Fans & pump")
        self._update_cooling_live(engine.read_status())

    def _pick_channel(self, key):
        self._cool_sel = key
        self._show_cooling()

    def _cooling_mode(self, d, ch, kind, mode):
        from .. import cooling
        cfg = self._cooling_cfg(d, ch)
        kw = {"mode": mode}
        if mode == "custom" and not cfg.get("points"):              # start from what it was following
            kw["points"] = [list(p) for p in cooling.points(kind, {"mode": cfg.get("mode", "balanced")})]
        self._set_cooling(d, ch, **kw)
        GLib.idle_add(lambda: (self._show_cooling(), False)[1])

    def _curve_changed(self, d, ch, kind, change):
        cfg = self._cooling_cfg(d, ch)
        if "duty" in change:
            self._set_cooling(d, ch, duty=change["duty"])
            return
        if cfg.get("mode") != "custom":
            self._set_cooling(d, ch, mode="custom", points=change["points"])
            GLib.idle_add(lambda: (self._show_cooling(), False)[1])
        else:
            self._set_cooling(d, ch, points=change["points"])

    def _cooling_release_all(self):
        for d in [d for d in self.devices if d.cooling]:
            for ch in d.cooling:
                self._cooling_cfg(d, ch)["mode"] = "motherboard"
        self.store.save()
        engine.ensure_running()
        self.toast("Fans and pump are back on motherboard control.")
        self._show_cooling()

    def _update_cooling_live(self, status):
        if not getattr(self, "_cool_sel", None) or getattr(self, "gauge", None) is None:
            return
        from .. import cooling
        sensors, duties = status.get("sensors", {}), status.get("cooling", {})
        dev_id, ch = self._cool_sel.split("/")
        d = self._device(dev_id)
        if d is None:
            return
        _label, kind, sensor = d.cooling[ch]
        cfg = self._cooling_cfg(d, ch)
        duty = duties.get(self._cool_sel)
        self.gauge.rpm, self.gauge.duty = sensors.get(sensor), duty
        src = cooling.SOURCES.get(cfg.get("source", "cpu"), "cpu.temp")
        v = self._screen_stats().values
        temp = {"cpu.temp": v.get("cpu_temp"), "gpu.temp": v.get("gpu_temp")}.get(src, sensors.get(src))
        self.curve.live = (temp, duty) if cfg.get("mode", "motherboard") != "motherboard" else (temp, None)
        self._cool_tiles["target"].set_label("motherboard" if duty is None else f"{duty}%")
        self._cool_tiles["temp"].set_label("—" if temp is None else f"{temp:.0f}°C")
        if "liquid" in self._cool_tiles and sensors.get("liquid.temp"):
            self._cool_tiles["liquid"].set_label(f"coolant {sensors['liquid.temp']:.1f} °C")

    def _set_cooling(self, device, ch, rebuild=False, **kw):
        if self._building:
            return
        self._cooling_cfg(device, ch).update(kw)
        self.store.save()
        engine.ensure_running()
        if rebuild:
            GLib.idle_add(lambda: (self.rescan(native=False), False)[1])

    # ---------- unsupported page ----------
    def _show_unsupported(self, u):
        name = u.openrgb_name or f"{u.usb.manufacturer} {u.usb.product}".strip() or u.usb.ids
        tv = Adw.ToolbarView()
        tv.add_top_bar(Adw.HeaderBar(show_title=False))
        page = Adw.StatusPage(icon_name="dialog-question-symbolic", title=name,
                              description=f"{u.reason}\nUSB ID {u.usb.ids}\n\n"
                                          "Send us its details and we'll build support. "
                                          "No serial numbers or personal info are included — "
                                          "you'll see exactly what is sent first.")
        btn = Gtk.Button(label="Request support", css_classes=["suggested-action", "pill", "glow-button"],
                         halign=Gtk.Align.CENTER)
        btn.connect("clicked", lambda *_: self._request_support(u))
        page.set_child(btn)
        tv.set_content(page)
        self.content_page.set_child(tv)
        self.content_page.set_title(name)

    def _request_support(self, u):
        text = report.build(u, self.board)
        view = Gtk.TextView(editable=False, monospace=True, wrap_mode=Gtk.WrapMode.WORD_CHAR,
                            top_margin=8, bottom_margin=8, left_margin=8, right_margin=8)
        view.get_buffer().set_text(text)
        sc = Gtk.ScrolledWindow(child=view, min_content_height=320, min_content_width=560)
        dlg = Adw.AlertDialog(heading="Request support",
                              body="This is everything that will be shared. Nothing is sent until you choose.")
        dlg.set_extra_child(sc)
        dlg.add_response("cancel", "Cancel")
        dlg.add_response("copy", "Copy")
        dlg.add_response("open", "Open GitHub issue")
        dlg.set_response_appearance("open", Adw.ResponseAppearance.SUGGESTED)

        def done(d, res):
            r = d.choose_finish(res)
            if r == "copy":
                self.get_clipboard().set(text)
                self.toast("Copied — paste it into a GitHub issue or message.")
            elif r == "open":
                self.open_url(report.issue_url(u, text))
        dlg.choose(self, None, done)

    # ---------- changes ----------
    def _change(self, key, rebuild=True, **kw):
        if self._building:
            return
        st = self.store.state_for(key)
        became_custom = key is not None and not self.store.is_custom(key)
        for k, v in kw.items():
            setattr(st, k, v)
        if key is None:      # All devices: everything syncs, own looks are dropped
            rejoined = [d for d in self.lights if self.store.is_custom(d.id)]
            for d in rejoined:
                self.store.clear_custom(d.id)
            became_custom = bool(rejoined)    # refresh the sidebar badges
        self.store.set_state(key, st)
        self.store.save()
        self._update_accent(st)
        engine.ensure_running()        # settings are saved; the engine notices and applies them
        if became_custom:
            GLib.idle_add(lambda: (self.rescan(native=False), False)[1])   # show the "custom" badge
        elif rebuild and "effect" in kw:
            GLib.idle_add(self._rebuild)

    def _set_color(self, key, index, h, rebuild=False):
        if self._building:
            return
        st = self.store.state_for(key)
        colors = list(st.colors)
        while len(colors) <= index:
            colors.append(h)
        colors[index] = h
        self._change(key, colors=colors, rebuild=False)
        if rebuild:
            GLib.idle_add(self._rebuild)

    def _rebuild(self):
        dev = None if self.current == ALL else self._device(self.current)
        if self.current == ALL or dev:
            self._show_lighting(dev)
        return False

    def identify(self, targets):
        engine.send_command(identify=[d.id for d in targets])

    def _rename(self, device, text):
        self.store.set_label(device.id, text.strip())
        self.store.save()
        self.rescan()

    def _option(self, device, key, value):
        self.store.set_option(device, key, value)
        self.store.save()
        engine.ensure_running()

    def _follow_all(self, device):
        self.store.clear_custom(device.id)
        self.store.save()
        self.rescan()

    def _update_accent(self, st):
        c = st.colors[0] if st.colors and st.effect not in ("rainbow", "spectrum", "off") else "#9d4dff"
        self.css.load_from_string(f":root {{ --accent-bg-color: {c}; --accent-color: {c}; }}")
        rgb = tuple(int(c[i:i + 2], 16) / 255 for i in (1, 3, 5))
        self.backdrop.accent = rgb
        if getattr(self, "graph", None) is not None:
            self.graph.accent = rgb

    def _poll_engine(self):
        """Show hardware errors reported by the engine (once each)."""
        status = engine.read_status()
        if self.current == COOLING:
            self._update_cooling_live(status)
        self._refresh_chips()
        if self.current == "console" and getattr(self, "graph", None) is not None:
            self.graph.nodes = self._console_nodes()
            self._console_core()
        errors = status.get("errors", {})
        for dev_id, msg in errors.items():
            if self._errors_seen.get(dev_id) != msg:
                d = self._device(dev_id)
                self.toast(f"{self._label(d) if d else dev_id}: {msg}")
        self._errors_seen = dict(errors)
        return True

    def toast(self, text):
        self.toasts.add_toast(Adw.Toast(title=text, timeout=4))
        return False

    # ---------- menu ----------
    def toggle_autostart(self, action, value):
        on = value.get_boolean()
        try:
            if on:
                os.makedirs(os.path.dirname(UNIT), exist_ok=True)
                with open(UNIT, "w") as f:
                    f.write(f"""[Unit]
Description={APP_NAME} lighting engine
After=graphical-session.target

[Service]
Type=simple
ExecStartPre=/bin/sleep 3
WorkingDirectory={ROOT}
ExecStart={sys.executable} -m luxwave engine
Restart=on-failure
RestartSec=5

[Install]
WantedBy=default.target
""")
                subprocess.run(["systemctl", "--user", "daemon-reload"], check=True)
                subprocess.run(["systemctl", "--user", "enable", "luxwave.service"], check=True)
                self.toast("LuxWave will start in the background at every login.")
            else:
                subprocess.run(["systemctl", "--user", "disable", "luxwave.service"])
                if os.path.exists(UNIT):
                    os.remove(UNIT)
                subprocess.run(["systemctl", "--user", "daemon-reload"])
                self.toast("LuxWave will no longer start at login.")
            action.set_state(value)
        except (OSError, subprocess.CalledProcessError) as e:
            self.toast(f"Couldn't change login setting: {e}")

    def about(self):
        dlg = Adw.AboutDialog(application_name=APP_NAME, version=VERSION, application_icon=APP_ID,
                              comments="RGB lighting and AIO screen control for Linux", website=REPO,
                              issue_url=f"{REPO}/issues", license_type=Gtk.License.GPL_3_0,
                              developer_name="LuxWave contributors")
        if DONATE_URL:
            dlg.add_link("Support LuxWave", DONATE_URL)
        dlg.present(self)

    def open_url(self, url):
        Gtk.UriLauncher.new(url).launch(self, None, None)

    def donate(self):
        if DONATE_URL:
            self.open_url(DONATE_URL)
        else:
            self.toast("The tip jar is coming soon. Thanks for wanting to support LuxWave!")

    QUICK_FIXES = ("• Lights don't change? Close other RGB apps (OpenRGB, vendor tools), then Menu → Rescan hardware.\n"
                   "• A device is missing? Install the udev rules (see README), then unplug/replug or reboot.\n"
                   "• No keyboard, mouse or RAM? Install OpenRGB — LuxWave uses it for those.\n"
                   "• AIO screen stays on the logo? Install ffmpeg.")

    def help(self):
        info = report.system_info(self.devices, engine.read_status().get("errors"))
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.append(Gtk.Label(label="What's going on?", xalign=0, css_classes=["heading"]))
        desc = Gtk.TextView(wrap_mode=Gtk.WrapMode.WORD_CHAR, top_margin=8, bottom_margin=8,
                            left_margin=8, right_margin=8, css_classes=["card"])
        box.append(Gtk.ScrolledWindow(child=desc, min_content_height=110, min_content_width=520))
        box.append(Gtk.Label(label="Shared with your message (no serial numbers or personal info):",
                             xalign=0, css_classes=["dim-label", "caption"]))
        box.append(Gtk.Label(label=info, xalign=0, wrap=True, selectable=True, css_classes=["caption"]))
        dlg = Adw.AlertDialog(heading="Get help", body=self.QUICK_FIXES)
        dlg.set_extra_child(box)
        for rid, label in (("cancel", "Cancel"), ("copy", "Copy"), ("bug", "Report a bug"),
                           ("question", "Ask a question")):
            dlg.add_response(rid, label)
        dlg.set_response_appearance("question", Adw.ResponseAppearance.SUGGESTED)

        def done(d, res):
            r = d.choose_finish(res)
            buf = desc.get_buffer()
            text = buf.get_text(buf.get_start_iter(), buf.get_end_iter(), False).strip()
            body = f"{text or '(describe the problem here)'}\n\n---\n{info}"
            if r == "copy":
                self.get_clipboard().set(body)
                self.toast("Copied — paste it wherever you're asking for help.")
            elif r in ("bug", "question"):
                title = (text.splitlines() or ["Help with LuxWave"])[0][:80]
                self.open_url(report.help_url(r, title, body))
        dlg.choose(self, None, done)


class App(Adw.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID)

    def do_startup(self):
        Adw.Application.do_startup(self)
        import signal
        for sig in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
            GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, sig, self._quit)

    def _quit(self):
        self.quit()
        return False

    def do_shutdown(self):
        win = self.props.active_window
        if win:
            win.shutdown()
        Adw.Application.do_shutdown(self)

    def do_activate(self):
        Adw.StyleManager.get_default().set_color_scheme(Adw.ColorScheme.FORCE_DARK)
        Gtk.Window.set_default_icon_name(APP_ID)
        widgets.load_fonts()
        css = Gtk.CssProvider()
        css.load_from_path(os.path.join(HERE, "style.css"))
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), css,
                                                  Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        win = self.props.active_window or Window(self)
        win.present()


def run():
    return App().run([])
