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
from . import layouts, preview, widgets  # noqa: E402
from .util import copy_into, paint, pick_file  # noqa: E402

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
        self.set_size_request(380, 320)
        self.devices, self.unsupported, self.board = [], [], {}
        self.native, self.bridged, self.bridge, self.bridge_state = [], [], None, "loading"
        self.lights, self.shown_unsupported = [], []
        self.current = "console"
        self._building = False
        self._page_n, self._shown_key, self._crumb = 0, None, ""
        self.css = Gtk.CssProvider()
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), self.css,
                                                  Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 1)
        self.content_page = _PageSlot(self)
        self._actions()

        # backdrop (dot grid + drifting glow) under everything
        self.backdrop = widgets.Backdrop(self._accent_rgb())
        overlay = Gtk.Overlay()
        overlay.set_child(self.backdrop)
        self.split = Adw.OverlaySplitView(css_classes=["backdrop-host"], min_sidebar_width=250, max_sidebar_width=250)
        overlay.add_overlay(self.split)
        self.toasts = Adw.ToastOverlay(child=overlay)
        self.set_content(self.toasts)

        self.rail = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, css_classes=["rail"], hexpand=False)
        self.split.set_sidebar(self.rail)
        main = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, hexpand=True)
        self.split.set_content(main)
        main.append(self._build_topbar())
        self.stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE, transition_duration=220,
                               hexpand=True, vexpand=True)
        main.append(self.stack)
        # small window: the rail folds away behind a button, and margins and headlines shrink
        small = Adw.Breakpoint.new(Adw.BreakpointCondition.parse("max-width: 860sp"))
        small.add_setter(self.split, "collapsed", True)
        small.add_setter(self.split, "show-sidebar", False)
        small.add_setter(self.rail_button, "visible", True)
        small.connect("apply", lambda *_: (self.add_css_class("compact"), self._set_crumb(self._crumb)))
        small.connect("unapply", lambda *_: (self.remove_css_class("compact"), self._set_crumb(self._crumb)))
        self.add_breakpoint(small)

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
        self.rail_button = Gtk.Button(icon_name="sidebar-show-symbolic", css_classes=["flat"], visible=False,
                                      valign=Gtk.Align.CENTER, tooltip_text="Show devices and pages")
        self.rail_button.connect("clicked", lambda *_: self.split.set_show_sidebar(True))
        bar.append(self.rail_button)
        self.crumb = Gtk.Label(css_classes=["crumb"], use_markup=True, xalign=0, ellipsize=3)
        bar.append(self.crumb)
        self.chips = layouts.box(layouts.FitLayout(8), margin_start=14, hexpand=True)
        bar.append(self.chips)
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
        self._crumb = title or ""
        here = _G.markup_escape_text(self._crumb)
        path = "" if self.has_css_class("compact") else "Console  /  "
        self.crumb.set_markup(f"{path}<span foreground='#e9ecf3'>{here}</span>" if self.current != "console"
                              else "<span foreground='#e9ecf3'>Console</span>")

    def _set_actions(self, *buttons):
        while (c := self.page_actions.get_first_child()) is not None:
            self.page_actions.remove(c)
        for b in buttons:
            self.page_actions.append(b)

    def _button(self, label, cb, primary=False, tooltip=None):
        b = Gtk.Button(child=Gtk.Label(label=label, ellipsize=3), valign=Gtk.Align.CENTER,
                       css_classes=["lux"] + (["primary"] if primary else []))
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
        b.connect("clicked", lambda *_: (self.split.get_collapsed() and self.split.set_show_sidebar(False),
                                         self._select(key)))
        return b

    def _build_rail(self):
        while (c := self.rail.get_first_child()) is not None:
            self.rail.remove(c)
        logo = Gtk.Box(spacing=10, css_classes=["logo"])
        logo.append(Gtk.Box(css_classes=["logo-mark"], valign=Gtk.Align.CENTER))
        logo.append(Gtk.Label(label=APP_NAME))
        self.rail.append(logo)
        self._nav_buttons = []
        has_screen = any(d.screen for d in self.devices)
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
            screens = [d for d in self.devices if d.screen]
            key = screens[0].id if screens else "console"
        if key not in ("console", ALL, COOLING) and not key.startswith("unsupported:") and self._device(key) is None:
            key = "console"
        dev = self._device(key)
        if dev is not None and not dev.lighting and not dev.screen:      # a fans-only hub
            self._cool_sel = f"{dev.id}/{next(iter(dev.cooling))}"
            key = COOLING
        self.current = key
        for b in getattr(self, "_nav_buttons", []):
            on = b.key == key or (b.key == "screen" and self._device(key) is not None and self._device(key).screen)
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
            if dev is not None and dev.screen:
                self._show_screen(dev)
            else:
                self._show_lighting(dev)

    def _present(self, widget):
        """Show a page with a short slide-up entrance."""
        self._page_n += 1
        self.content_page.child = widget
        layouts.wheel_scrolls_page(widget)
        name = f"p{self._page_n}"
        widget.add_css_class("page")
        self.stack.add_named(widget, name)
        old = self.stack.get_visible_child()
        if self._shown_key == self.current:              # same page, redrawn after a change: stay where we were
            self._keep_scroll(old, widget)
        self._shown_key = self.current
        self.stack.set_visible_child_name(name)
        if old is not None and old is not widget:
            GLib.timeout_add(400, lambda: (old.get_parent() is self.stack and self.stack.remove(old), False)[1])

    @staticmethod
    def _keep_scroll(old, new):
        if not (isinstance(old, Gtk.ScrolledWindow) and isinstance(new, Gtk.ScrolledWindow)):
            return
        y = old.get_vadjustment().get_value()
        if y <= 0:
            return

        def ready(adj):                                  # the new page gets its height a moment later
            if adj.get_upper() > adj.get_page_size() > 0:
                adj.disconnect(handler)
                adj.set_value(y)
        handler = new.get_vadjustment().connect("changed", ready)

    def _page(self, *children):
        """A scrolling page body with the standard margins."""
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, css_classes=["page-body"])
        for c in children:
            box.append(c)
        return Gtk.ScrolledWindow(child=box, vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER)

    # ---------- console ----------
    def _console_nodes(self):
        sensors = engine.read_status().get("sensors", {})
        nodes = []
        for d in self.devices:
            if not d.lighting and not d.screen:          # fans-only hub
                tag = "" if d.status == "verified" else " · experimental"
                nodes.append({"id": d.id, "title": self._label(d), "colors": None, "sub": f"fans{tag}"})
                continue
            if d.screen:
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
        title = Gtk.Label(xalign=0, css_classes=["headline"], use_markup=True, margin_top=6, wrap=True)
        title.set_markup("Every light, <span font_family='serif' style='italic' weight='normal' "
                         f"foreground='{acc}'>in sync.</span>" if not custom else
                         f"Your setup, <span font_family='serif' style='italic' weight='normal' foreground='{acc}'>"
                         "your way.</span>")
        head.append(title)
        what = f"{eff} across {len(self.lights) - len(custom)} lights"
        if custom:
            what += f" · {len(custom)} with their own look"
        head.append(Gtk.Label(label=what + ". Click a device to open it.", xalign=0, css_classes=["lede"], wrap=True))
        self.graph = widgets.NodeGraph(self._select, self._accent_rgb())
        self.graph.nodes = self._console_nodes()
        board = self.board.get("name") or "Your PC"
        self.graph.core = {"title": board.split("(")[-1].rstrip(")") if "(" in board else board, "sub": ""}
        self._console_core()
        self._set_actions(self._button("✦ Sync all", self._sync_all, primary=True,
                                       tooltip="Give every device the All devices look again"))
        page = self._page(head, self.graph, self._look_dock())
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
        dock = layouts.box(layouts.WrapLayout(14, 12), css_classes=["glass", "dock"])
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
        swatches = layouts.box(layouts.WrapLayout(10), halign=Gtk.Align.END)
        dock.append(swatches)
        for h in PRESETS:
            b = Gtk.Button(css_classes=["swatch"], tooltip_text=h, valign=Gtk.Align.CENTER)
            paint(b, h)
            b.connect("clicked", lambda *_, h=h: self._set_color(None, 0, h, rebuild=True))
            swatches.append(b)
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

    HERO_KIND = {"slinf": "fans", "ga2lcd": "ring", "strimer": "strips", "msi761": "board"}
    MOOD = {"static": "glowing", "off": "resting", "breathing": "breathing", "rainbow": "in color",
            "spectrum": "in color"}

    def _hero_kind(self, device):
        if device is None:
            return "bar"
        if device.driver == "openrgb":
            return {"dram": "dram", "keyboard": "keyboard", "mouse": "mouse"}.get(device.kind, "bar")
        return self.HERO_KIND.get(device.driver, "bar")

    def _hero(self, device, st):
        """The live drawing of the device at the top of its page, with its name and status."""
        key = device.id if device else None
        sensors = engine.read_status().get("sensors", {})
        count = None
        if device is not None and device.driver == "slinf":
            ports = [p for p in range(1, 5) if sensors.get(f"fan{p}.rpm")] or [1, 2]
            count = [min(4, int(device.options.get(f"fans_port{p}", 3))) for p in ports][:2]

        def getter():
            s2 = self.store.state_for(key)
            eff = device.pick_effect(s2.effect) if device else s2.effect
            return eff, (None if device and eff in device.preset_colors else s2.rgb()), s2.speed
        draw = widgets.DeviceHero(self._hero_kind(device), getter, count)
        acc = "#%02x%02x%02x" % tuple(round(c * 255) for c in self._accent_rgb())
        left = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, margin_start=24, margin_top=20,
                       margin_end=16)
        cap = "ALL DEVICES" if device is None else f"LIVE · {device.vendor.upper()}"
        left.append(Gtk.Label(label=cap, xalign=0, css_classes=["section-title"], margin_top=0, ellipsize=3,
                              max_width_chars=40))
        title = Gtk.Label(xalign=0, css_classes=["hero-title"], use_markup=True, wrap=True)
        name = GLib.markup_escape_text(self._label(device) if device else "All devices")
        eff = device.pick_effect(st.effect) if device else st.effect
        mood = self.MOOD.get(eff, "in motion")
        title.set_markup(f"{name} <span font_family='serif' style='italic' weight='normal' foreground='{acc}'>"
                         f"— {mood}.</span>")
        left.append(title)
        if device is None:
            custom = [self._label(d) for d in self.lights if self.store.is_custom(d.id)]
            note = (f"{len(self.lights)} lights · changes here apply to all of them" +
                    (f" (syncs {len(custom)} with their own look)" if custom else ""))
            c = widgets.chip(GLib.markup_escape_text(note), "accent")
            c.set_halign(Gtk.Align.START)
            c.label.set_ellipsize(3)
            left.append(c)
        elif self.store.is_custom(device.id):
            row = layouts.box(layouts.WrapLayout(8))
            row.append(widgets.chip("own look", "accent"))
            row.append(self._button("Use All devices look", lambda: self._follow_all(device)))
            left.append(row)
        else:
            follow = widgets.chip("follows All devices", "ok")
            follow.set_halign(Gtk.Align.START)
            follow.set_tooltip_text("Changing something here gives it its own look until you next change All devices")
            left.append(follow)
        right = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, margin_end=28)
        stats = []
        if device is not None and device.cooling:
            for _ch, (label, _k, sensor) in device.cooling.items():
                if sensors.get(sensor):
                    stats.append((f"RPM · {label.upper()}", f"{sensors[sensor]:,}"))
        if not stats:
            stats = [("EFFECT", EFFECTS.get(eff, (eff,))[0]), ("BRIGHTNESS", f"{st.brightness}%")]
        for cap2, val in stats[:3]:
            right.append(Gtk.Label(label=cap2, xalign=1, css_classes=["section-title"], margin_top=6))
            right.append(Gtk.Label(label=val, xalign=1, css_classes=["big-number"]))
        return layouts.box(layouts.HeroLayout(), draw, left, right, css_classes=["glass", "hero"])

    def _show_lighting(self, device):
        self._building = True
        key = device.id if device else None
        st = self.store.state_for(key)
        tab = getattr(self, "_dev_tab", "lighting") if device is not None else "lighting"
        tabs = Gtk.Box(spacing=6)
        group = None
        for t, label in (("lighting", "Lighting"), ("fans", "Fans"), ("settings", "Settings")):
            if (t == "fans" and not (device and device.cooling)) or (t == "settings" and device is None):
                continue
            b = Gtk.ToggleButton(label=label, css_classes=["tab"], active=t == tab)
            if group:
                b.set_group(group)
            group = group or b
            b.connect("toggled", lambda btn, t=t: btn.get_active() and self._device_tab(device, t))
            tabs.append(b)
        body = self._settings_tab(device) if tab == "settings" else self._lighting_tab(device, st)
        actions = [self._button("◎ Identify", lambda: self.identify([device]))] if device else []
        self._set_actions(*actions)
        self._present(self._page(self._hero(device, st), tabs, body))
        self._set_crumb(self._label(device) if device else "Lighting")
        self._update_accent(st)
        self._building = False

    def _device_tab(self, device, tab):
        if tab == "fans":
            self._cool_sel = f"{device.id}/{next(iter(device.cooling))}"
            self._select(COOLING)
            return
        self._dev_tab = tab
        GLib.idle_add(lambda: (self._show_lighting(device), False)[1])

    def _lighting_tab(self, device, st):
        key = device.id if device else None
        targets = self._targets(device)
        if device is None:
            effects = [e for e in EFFECTS if all(e in d.effects for d in self.lights)] or ["static", "off"]
            soon = []
        else:
            effects = [e for e in EFFECTS if e in device.effects]
            soon = [e for e in device.planned if e not in device.effects]
        max_colors = max([d.max_colors for d in (targets or self.lights)] or [1])
        presets = device.preset_colors if device else set()

        left = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10, css_classes=["glass"], hexpand=True)
        left.append(Gtk.Label(label=f"EFFECT · {len(effects)} {'ON EVERY DEVICE' if device is None else 'ON THIS DEVICE'}",
                              xalign=0, css_classes=["section-title"], margin_top=0))
        flow = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, homogeneous=True, max_children_per_line=6,
                           min_children_per_line=2, column_spacing=10, row_spacing=10)
        group = None
        for e in effects + soon:
            btn = Gtk.ToggleButton(css_classes=["effect-tile"], active=(e == st.effect))
            if group:
                btn.set_group(group)
            group = group or btn
            inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            look = device.previews.get(e, e) if device else e
            pv = Preview(lambda e=e, look=look: (look, None if e in presets else self.store.state_for(key).rgb(),
                                                 self.store.state_for(key).speed, 100), 52, radius=9)
            ov = Gtk.Overlay(child=pv)
            if e in soon:
                pill = Gtk.Label(label="COMING SOON", css_classes=["pill-soon"], halign=Gtk.Align.CENTER,
                                 valign=Gtk.Align.END, margin_bottom=4)
                ov.add_overlay(pill)
                btn.add_css_class("coming-soon")
                btn.set_sensitive(False)
            inner.append(ov)
            inner.append(Gtk.Label(label=EFFECTS[e][0], ellipsize=3))
            btn.set_child(inner)
            btn.connect("toggled", lambda b, e=e: b.get_active() and self._change(key, effect=e))
            flow.append(btn)
        left.append(flow)
        left.append(Gtk.Label(label="FEEL", xalign=0, css_classes=["section-title"]))
        feel = Gtk.Grid(column_spacing=18, row_spacing=12)
        for i, (name, lo, hi, step, val, cb) in enumerate((
                ("Speed", 0, 4, 1, st.speed, lambda v: self._change(key, speed=int(round(v)), rebuild=False)),
                ("Brightness", 5, 100, 5, st.brightness, lambda v: self._change(key, brightness=int(v), rebuild=False)))):
            feel.attach(Gtk.Label(label=name, xalign=0), 0, i, 1, 1)
            sc = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, lo, hi, step)
            sc.set_value(val)
            sc.set_hexpand(True)
            sc.set_draw_value(False)
            vl = Gtk.Label(label=f"{int(val * 25) if name == 'Speed' else int(val)}%", css_classes=["mono", "dim"],
                           width_chars=5, xalign=1)
            sc.connect("value-changed", lambda s, cb=cb, vl=vl, name=name: (
                cb(s.get_value()), vl.set_label(f"{int(round(s.get_value()) * 25) if name == 'Speed' else int(s.get_value())}%")))
            feel.attach(sc, 1, i, 1, 1)
            feel.attach(vl, 2, i, 1, 1)
        left.append(feel)

        right = self._color_panel(key, st, max_colors)
        uses_colors = EFFECTS.get(st.effect, ("", True))[1] and not (device and st.effect in presets)
        right.set_sensitive(uses_colors)
        if not uses_colors:
            right.set_tooltip_text("This effect uses its own colors")
        return layouts.box(layouts.ColumnsLayout(820, side=380), left, right)

    def _color_panel(self, key, st, max_colors):
        """Hue ring + color slots + quick swatches + hex field."""
        panel = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, css_classes=["glass"])
        colors = list(st.colors[:max_colors]) or ["#ff0000"]
        self.slot = min(getattr(self, "slot", 0), len(colors) - 1)
        panel.append(Gtk.Label(label=f"COLOR · {self.slot + 1} OF {max_colors}" if max_colors > 1 else "COLOR",
                               xalign=0, css_classes=["section-title"], margin_top=0))
        slots = layouts.box(layouts.WrapLayout(10))
        slot_buttons = []

        def pick(h, rebuild=False):
            self._set_color(key, self.slot, h, rebuild=rebuild)
            paint(slot_buttons[self.slot], h)
            hexe.set_text(h.upper())
        ring = widgets.HueRing(lambda h: pick(h))
        ring.set_color(colors[self.slot])
        ring.set_halign(Gtk.Align.CENTER)
        panel.append(ring)
        for i, h in enumerate(colors):
            b = Gtk.Button(css_classes=["slot"] + (["selected"] if i == self.slot else []), tooltip_text=h)
            paint(b, h)
            b.connect("clicked", lambda _b, i=i: (setattr(self, "slot", i), self._rebuild()))
            slot_buttons.append(b)
            slots.append(b)
        if len(colors) < max_colors:
            add = Gtk.Button(label="＋", css_classes=["slot", "slot-add"], tooltip_text="Add a color")
            add.connect("clicked", lambda *_: self._add_color(key, colors))
            slots.append(add)
        if len(colors) > 1:
            rm = Gtk.Button(icon_name="user-trash-symbolic", css_classes=["flat", "circular"], valign=Gtk.Align.CENTER,
                            tooltip_text="Remove the selected color")
            rm.connect("clicked", lambda *_: self._remove_color(key, colors))
            slots.append(rm)
        hexe = Gtk.Entry(text=colors[self.slot].upper(), max_length=7, width_chars=8, css_classes=["mono"],
                         max_width_chars=8, halign=Gtk.Align.END)

        def typed(e):
            v = e.get_text().strip()
            v = v if v.startswith("#") else "#" + v
            if len(v) == 7 and all(c in "0123456789abcdefABCDEF" for c in v[1:]):
                ring.set_color(v.lower())
                pick(v.lower())
        hexe.connect("activate", typed)
        slots.append(hexe)
        panel.append(slots)
        sw = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, max_children_per_line=10, min_children_per_line=5,
                         column_spacing=8, row_spacing=8)
        for h in PRESETS:
            b = Gtk.Button(css_classes=["swatch"], tooltip_text=h)
            paint(b, h)
            b.connect("clicked", lambda *_, h=h: (ring.set_color(h), pick(h)))
            sw.append(b)
        panel.append(sw)
        if max_colors > 1:
            panel.append(Gtk.Label(label="Extra colors alternate across fans and LEDs.", xalign=0,
                                   css_classes=["dim"], wrap=True))
        return panel

    def _settings_tab(self, device):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, css_classes=["glass"])
        dl = Gtk.ListBox(css_classes=["boxed-list"], selection_mode=Gtk.SelectionMode.NONE)
        name = Adw.EntryRow(title="Name", text=self._label(device), show_apply_button=True)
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
        dl.append(Adw.ActionRow(title="Hardware", subtitle=f"{device.vendor}  ·  {where}", use_markup=False))
        level = Adw.ActionRow(title="Support level", use_markup=False,
                              subtitle="Verified on real hardware" if device.status == "verified"
                              else "Experimental — please report how it works")
        if device.status != "verified":
            b = self._button("Report how it worked", lambda *_: self.open_url(
                report.device_report_url(device, self.devices)))
            b.set_valign(Gtk.Align.CENTER)
            level.add_suffix(b)
        dl.append(level)
        box.append(dl)
        return box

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

    def _theme_area(self, theme_getter, size, rotation=0):
        """A live render of a theme (what the pump shows), drawn at the given size."""
        from ..themes import Renderer, flat_values
        stats = self._screen_stats()
        state = {"rend": None, "id": None}

        def draw(_a, cr, w, h):
            th = theme_getter()
            if th is None:
                return
            if state["id"] != (th.id, th.folder):
                if state["rend"]:
                    state["rend"].close()
                state["rend"], state["id"] = Renderer(th, self._accent_rgb(), rotation), (th.id, th.folder)
            side = min(w, h)
            cr.translate((w - side) / 2, (h - side) / 2)
            widgets.rounded(cr, 0, 0, side, side, max(6, side * 0.03))
            cr.clip()
            vals = flat_values({**stats.values, "hw": engine.read_status().get("sensors", {})})
            state["rend"].draw(cr, side, vals, time.monotonic())
        area = Gtk.DrawingArea()
        area.set_draw_func(draw)
        area.add_tick_callback(lambda a, _c: (a.queue_draw(), True)[1])
        area.connect("unrealize", lambda *_: state["rend"] and state["rend"].close())
        return layouts.box(layouts.SquareLayout(size, 120), area, halign=Gtk.Align.CENTER)

    def _show_screen(self, device):
        from ..themes import get_theme, list_themes
        cfg = self.store.screen(device.id)
        mode = cfg.get("mode") or ("media" if cfg.get("source") else "logo")
        current = cfg.get("theme") or "aurora"
        acc = "#%02x%02x%02x" % tuple(round(c * 255) for c in self._accent_rgb())

        # left: the live mirror in a device frame
        frame = Gtk.Box(css_classes=["screen-frame"], halign=Gtk.Align.CENTER, valign=Gtk.Align.START)
        if mode == "theme":
            frame.append(self._theme_area(lambda: get_theme(current), 460, int(cfg.get("rotation", 0))))
        elif mode == "media" and cfg.get("source") and os.path.exists(cfg["source"]):
            ext = os.path.splitext(cfg["source"])[1].lower()
            if ext in (".gif", ".png", ".jpg", ".jpeg", ".webp", ".bmp"):
                pic = Gtk.Picture.new_for_filename(cfg["source"])
            else:
                pic = Gtk.Video.new_for_filename(cfg["source"])
                pic.set_autoplay(True)
                pic.set_loop(True)
            pic.set_content_fit(Gtk.ContentFit.COVER)
            frame.append(layouts.box(layouts.SquareLayout(460), pic))
        else:
            lab = Gtk.Label(label="Built-in logo" if mode == "logo" else "Nothing chosen yet", css_classes=["dim"])
            frame.append(layouts.box(layouts.SquareLayout(460), lab))
        leftcol = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        leftcol.append(frame)
        leftcol.append(Gtk.Label(label="LIVE PREVIEW — what's on your pump right now", xalign=0, wrap=True,
                                 css_classes=["section-title"]))

        # right: headline, mode, themes, settings
        right = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14, hexpand=True)
        head = Gtk.Label(xalign=0, css_classes=["headline"], use_markup=True, wrap=True)
        head.set_markup("Your screen, <span font_family='serif' style='italic' weight='normal' "
                        f"foreground='{acc}'>alive.</span>")
        right.append(head)
        seg = layouts.box(layouts.WrapLayout(6))
        group = None
        for key, label in (("theme", "Live theme"), ("media", "Picture / GIF / video"), ("logo", "Logo")):
            b = Gtk.ToggleButton(label=label, css_classes=["seg-chip"], active=(key == mode))
            if group:
                b.set_group(group)
            group = group or b
            b.connect("toggled", lambda btn, key=key: btn.get_active() and key != mode and self._set_screen(device, mode=key))
            seg.append(b)
        right.append(seg)
        if mode == "theme":
            themes = list_themes()
            right.append(Gtk.Label(label=f"THEMES · {len(themes)}", xalign=0, css_classes=["section-title"]))
            flow = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, homogeneous=True, max_children_per_line=4,
                               min_children_per_line=1, column_spacing=12, row_spacing=12)
            for th in themes:
                card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6,
                               css_classes=["theme-card"] + (["selected"] if th.id == current else []))
                pick = Gtk.Button(child=self._theme_area(lambda th=th: th, 150), css_classes=["theme-pick"],
                                  tooltip_text=f"Show {th.name} on the screen")
                pick.connect("clicked", lambda *_, th=th: self._set_screen(device, mode="theme", theme=th.id))
                card.append(pick)
                row = Gtk.Box(spacing=4)
                row.append(Gtk.Label(label=th.name, xalign=0, hexpand=True, ellipsize=3, max_width_chars=12))
                if th.id == current:
                    row.append(Gtk.Label(label="● on", css_classes=["mono", "on-tag"]))
                ed = Gtk.Button(icon_name="document-edit-symbolic", css_classes=["flat", "circular"],
                                tooltip_text="Edit in Theme studio (built-in themes are copied first)")
                ed.connect("clicked", lambda *_, th=th: self._edit_theme(device, th))
                row.append(ed)
                if not th.builtin:
                    rm = Gtk.Button(icon_name="user-trash-symbolic", css_classes=["flat", "circular"],
                                    tooltip_text="Delete this theme")
                    rm.connect("clicked", lambda *_, th=th: self._delete_theme(device, th))
                    row.append(rm)
                card.append(row)
                flow.append(card)
            for label, cb in (("＋  New theme", lambda: self._edit_theme(device, None)),
                              ("⇣  Import", lambda: self._import_theme(device))):
                b = Gtk.Button(label=label, css_classes=["theme-card", "ghost-card"])
                b.set_size_request(-1, 196)
                b.connect("clicked", lambda *_, cb=cb: cb())
                flow.append(b)
            right.append(flow)
        elif mode == "media":
            b = self._button("Choose image, GIF or video…", lambda: self._pick_media(device), primary=True)
            b.set_halign(Gtk.Align.START)
            right.append(b)
            right.append(Gtk.Label(label="Square pictures look best. GIFs and videos loop.", xalign=0, wrap=True,
                                   css_classes=["dim"]))
        else:
            right.append(Gtk.Label(label="The screen shows its built-in logo.", xalign=0, css_classes=["dim"]))
        if mode != "logo":
            settings = Gtk.Grid(column_spacing=16, row_spacing=14, css_classes=["glass"])
            settings.attach(Gtk.Label(label="Brightness", xalign=0), 0, 0, 1, 1)
            sc = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 10, 100, 5)
            sc.set_value(cfg["brightness"])
            sc.set_hexpand(True)
            sc.set_draw_value(False)
            sc.connect("value-changed", lambda s: self._set_screen(device, rebuild=False, brightness=int(s.get_value())))
            settings.attach(sc, 1, 0, 1, 1)
            settings.attach(Gtk.Label(label="Rotation", xalign=0), 0, 1, 1, 1)
            rots = layouts.box(layouts.WrapLayout(6), hexpand=True)
            group = None
            for deg in (0, 90, 180, 270):
                b = Gtk.ToggleButton(label=f"{deg}°", css_classes=["seg-chip"], active=int(cfg.get("rotation", 0)) == deg)
                if group:
                    b.set_group(group)
                group = group or b
                b.connect("toggled", lambda btn, deg=deg: btn.get_active() and self._set_screen(device, rotation=deg))
                rots.append(b)
            settings.attach(rots, 1, 1, 1, 1)
            right.append(settings)
        row = layouts.box(layouts.ColumnsLayout(800, grow=1, spacing=32), leftcol, right)
        actions = []
        if mode == "theme":
            actions.append(self._button("✎ Edit in Theme studio", lambda: self._edit_theme(device, get_theme(current)),
                                        primary=True))
        self._set_actions(*actions)
        self._present(self._page(row))
        self._set_crumb(self._label(device))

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
        head = Gtk.Label(xalign=0, css_classes=["headline"], use_markup=True, wrap=True)
        head.set_markup("Fans &amp; pump, <span font_family='serif' style='italic' weight='normal' "
                        f"foreground='{acc}'>your curve.</span>")
        tabs = layouts.box(layouts.WrapLayout(6), margin_top=6)
        group = None
        sensors = engine.read_status().get("sensors", {})
        several = len({d.id for d, _ch, _l, kind, _s in chans if kind == "fan"}) > 1
        for (cd, _ch, label, kind, sensor), key in zip(chans, keys):
            rpm = sensors.get(sensor)
            if several and kind == "fan":                 # two hubs both have a "Port 1"
                label = f"{self._label(cd)} · {label.replace(' fans', '')}"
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
        locked = d.status != "verified" and not self._experimental_ok(d)
        if d.status != "verified":
            left.append(self._experimental_banner(d, locked))
        bar = layouts.box(layouts.WrapLayout(6), sensitive=not locked)
        group = None
        for m in cooling.MODES:
            b = Gtk.ToggleButton(label=MODE_LABELS[m].replace(" (default)", ""), css_classes=["seg-chip"], active=m == mode)
            if group:
                b.set_group(group)
            group = group or b
            b.connect("toggled", lambda btn, m=m: btn.get_active() and self._cooling_mode(d, ch, kind, m))
            bar.append(b)
        if mode not in ("motherboard", "fixed"):
            follows = Gtk.Box(spacing=8, halign=Gtk.Align.END)
            bar.append(follows)
            follows.append(Gtk.Label(label="FOLLOWS", css_classes=["section-title"], margin_top=0, valign=Gtk.Align.CENTER))
            srcs = list(SOURCE_LABELS)
            dd = Gtk.DropDown(model=Gtk.StringList.new([SOURCE_LABELS[x] for x in srcs]), valign=Gtk.Align.CENTER)
            dd.set_selected(srcs.index(cfg.get("source", "cpu")))
            dd.connect("notify::selected", lambda w, _p: self._set_cooling(d, ch, source=srcs[w.get_selected()]))
            follows.append(dd)
        left.append(bar)
        self.curve = widgets.CurveEditor(lambda change: self._curve_changed(d, ch, kind, change), self._accent_rgb())
        self.curve.floor, self.curve.emergency = floor, cooling.EMERGENCY_C
        self.curve.disabled = mode == "motherboard" or locked
        self.curve.fixed = int(cfg.get("duty", 60)) if mode == "fixed" else None
        self.curve.points = [tuple(p) for p in cooling.points(kind, cfg)]
        left.append(self.curve)
        left.append(Gtk.Label(label="Drag points to shape the curve · double-click empty space to add a point, "
                                    "a point to remove it · dragging a preset makes it your own (Custom)",
                              xalign=0, wrap=True, css_classes=["dim", "mono"]))

        right = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, css_classes=["glass"])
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
        row = layouts.box(layouts.ColumnsLayout(860, side=330), left, right)
        self._set_actions(self._button("Hand all back to motherboard", self._cooling_release_all))
        self._present(self._page(head, tabs, row))
        self._set_crumb("Fans & pump")
        self._update_cooling_live(engine.read_status())

    def _experimental_ok(self, d):
        return d.id in self.store.data.get("experimental_ok", [])

    def _experimental_banner(self, d, locked):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, css_classes=["tile"])
        box.append(Gtk.Label(label="EXPERIMENTAL", xalign=0, css_classes=["section-title"], margin_top=0))
        text = (f"LuxWave hasn't been tested on the {d.vendor} yet. "
                + (f"{d.credit}. " if d.credit else "")
                + ("Until you turn it on, LuxWave leaves this hub alone and your motherboard stays in control."
                   if locked else "Fans still never go below the safety floor, go to full speed when it's hot, "
                   "and go back to the motherboard when LuxWave stops. Please report how it worked!"))
        box.append(Gtk.Label(label=text, xalign=0, wrap=True, css_classes=["dim"]))
        row = layouts.box(layouts.WrapLayout(8))
        if locked:
            row.append(self._button("Turn on experimental fan control", lambda *_: self._set_experimental(d, True),
                                    primary=True))
        else:
            row.append(self._button("Report how it worked", lambda *_: self.open_url(
                report.device_report_url(d, self.devices)), primary=True))
            row.append(self._button("Turn off", lambda *_: self._set_experimental(d, False)))
        box.append(row)
        return box

    def _set_experimental(self, d, on):
        ok = [i for i in self.store.data.get("experimental_ok", []) if i != d.id]
        if on:
            ok.append(d.id)
        else:
            for ch in d.cooling:                      # the engine hands these back to the motherboard
                self._cooling_cfg(d, ch)["mode"] = "motherboard"
        self.store.data["experimental_ok"] = ok
        self.store.save()
        engine.ensure_running()
        self._show_cooling()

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
        sc = Gtk.ScrolledWindow(child=view, min_content_height=320, min_content_width=self._dialog_width(560))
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
        if self.current == ALL or (dev is not None and dev.lighting):   # never the screen page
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

    def _dialog_width(self, wanted):
        return max(240, min(wanted, self.get_width() - 100))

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
        box.append(Gtk.ScrolledWindow(child=desc, min_content_height=110, min_content_width=self._dialog_width(520)))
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
