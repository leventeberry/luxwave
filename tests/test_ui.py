"""Builds every page of the window and the theme editor with fake devices (needs a display)."""
import os

import pytest

if not (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY")):
    pytest.skip("no display", allow_module_level=True)
gi = pytest.importorskip("gi")
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw  # noqa: E402

from conftest import usb  # noqa: E402
from luxwave.detect import Unsupported  # noqa: E402
from luxwave.drivers import ga2lcd, ga2lcd_screen, msi761, slinf, strimer, unihub  # noqa: E402


@pytest.fixture(scope="module")
def window():
    from luxwave.ui import window as W
    Adw.init()
    devices = [slinf.SLInfinity(usb(0x0CF2, 0xA102)), msi761.MSI761(usb(0x0DB0, 0x0076), {}),
               ga2lcd.GalahadLCD(usb(0x0416, 0x7395)), ga2lcd_screen.GalahadScreen(usb(0x0416, 0x7395)),
               strimer.StrimerWireless(usb(0x0416, 0x8040)), unihub.UniHubFans(usb(0x0CF2, 0xA103))]
    unsupported = [Unsupported(usb(0x1B1C, 0x1234), "Possible RGB controller")]
    mp = pytest.MonkeyPatch()
    mp.setattr(W, "scan", lambda: (list(devices), list(unsupported), {"name": "Test board"}))
    mp.setattr(W, "start_bridge", lambda native, spawn=False: (_ for _ in ()).throw(RuntimeError("no OpenRGB")))
    mp.setattr(W.engine, "ensure_running", lambda: False)
    mp.setattr(W.engine, "send_command", lambda **kw: None)
    opened = []
    mp.setattr(W.Window, "open_url", lambda self, url: opened.append(url))     # tests never open a browser
    app = Adw.Application(application_id="io.github.test.LuxWaveUI")
    app.register(None)
    win = W.Window(app)
    win.opened = opened
    yield W, win
    win.shutdown()
    mp.undo()


def test_every_page_builds(window):
    W, win = window
    keys = ["console", W.ALL, W.COOLING] + [d.id for d in win.devices] + ["unsupported:0"]
    for key in keys:
        win._select(key)
        fans_only = win._device(key) is not None and not win._device(key).lighting and not win._device(key).screen
        assert win.current == (W.COOLING if fans_only else key)
        assert win.content_page.get_child() is not None


def test_changes_save_and_all_devices_resyncs(window, fresh_state):
    W, win = window
    ring = next(d for d in win.devices if d.driver == "ga2lcd")
    win._change(ring.id, effect="breathing")
    assert win.store.is_custom(ring.id)
    win._change(None, colors=["#00ff00"])
    assert not win.store.is_custom(ring.id)                  # All devices wins
    assert win.store.state_for(ring.id).colors == ["#00ff00"]
    win._set_color(None, 1, "#0000ff")
    assert win.store.state_for(None).colors == ["#00ff00", "#0000ff"]


def test_look_change_on_screen_page_keeps_screen_page(window, fresh_state):
    W, win = window
    screen = next(d for d in win.devices if not d.lighting)
    win._select(screen.id)
    win._change(None, effect="rainbow")      # e.g. from another window; used to crash rebuilding a lighting page
    win._rebuild()
    assert win.current == screen.id


def test_experimental_hub_needs_opt_in(window, fresh_state):
    W, win = window
    hub = next(d for d in win.devices if d.driver == "unihub")
    win._select(hub.id)                                  # a fans-only hub opens Fans & pump on its first port
    assert win.current == W.COOLING and win._cool_sel == f"{hub.id}/1"
    assert not win._experimental_ok(hub)
    win._set_experimental(hub, True)
    assert win._experimental_ok(hub)
    win._cooling_cfg(hub, "1")["mode"] = "quiet"
    win._set_experimental(hub, False)                    # turning it off hands every port back
    assert not win._experimental_ok(hub)
    assert all(win._cooling_cfg(hub, ch)["mode"] == "motherboard" for ch in hub.cooling)
    win._console_nodes()


def test_menu_dialogs_open(window):
    W, win = window
    win.help()
    win.about()
    win.donate()
    assert win.opened and "sponsors" in win.opened[-1]


def test_editor_adds_and_edits_every_element(window):
    from luxwave import themes
    from luxwave.ui.editor import NEW, Editor
    W, win = window
    th = themes.new_theme("UI test")
    ed = Editor(win, th, "ga2screen:0416:7395", win.store)
    ed._pick_image = lambda el, key="src": None
    for kind in NEW:
        ed._add(kind)
        assert ed.elements[-1]["type"] == kind and ed.sel == len(ed.elements) - 1
    from gi.repository import Gdk

    from luxwave.themes import screens
    for sc in screens.SCREENS:                                # every preview shape draws
        ed._set_screen(sc)
        ed._geom(800, 600)
    x0 = ed.elements[ed.sel]["x"]
    assert ed._key(None, Gdk.keyval_from_name("Right"), 0, Gdk.ModifierType.SHIFT_MASK)
    assert ed.elements[ed.sel]["x"] == x0 + 10
    win.store.set_screen("ga2screen:0416:7395", mode="media", source="/tmp/x.mp4")
    win.store.save()
    ed.live.set_active(True)                                  # pump shows the theme being edited …
    assert win.store.screen("ga2screen:0416:7395")["mode"] == "theme"
    ed.live.set_active(False)                                 # … and goes back to what it showed before
    from luxwave.state import Store
    assert Store().screen("ga2screen:0416:7395")["mode"] == "media"
    n = len(ed.elements)
    ed._save()
    ed._add("circle")
    ed._save()
    assert len(ed.elements) == n + 1
    ed.undo()
    assert len(ed.elements) == n                              # undo removes the circle again
    ed.redo()
    assert len(ed.elements) == n + 1
    ed._delete_last = None
    ed.sel = len(ed.elements) - 1
    ed._dup()
    ed._move(-1)
    ed._delete()
    ed._select(None)                                          # background / theme panel
    ed._save()
    assert len(themes.Theme(th.folder).data["elements"]) == len(NEW) + 2
    ed.close()
    themes.delete_theme(th)


def test_layer_names_are_readable():
    from luxwave.themes import list_themes
    from luxwave.ui.editor import layer_name
    assert layer_name({"type": "text", "text": "{time:%H:%M}"}) == "Clock"
    assert layer_name({"type": "text", "text": "{cpu.load:.0f}% · {cpu.freq:.1f} GHz"}) == "CPU load · CPU clock"
    assert layer_name({"type": "gauge", "value": "cpu.temp"}) == "CPU temperature ring"
    assert layer_name({"type": "text", "text": "{cpu.temp}", "name": "Mine"}) == "Mine"
    for t in list_themes():
        for el in t.data["elements"]:
            assert "{" not in layer_name(el), (t.id, el)


def test_pages_fit_a_small_window_and_scroll(window, fresh_state):
    from gi.repository import Gtk
    W, win = window
    win.add_css_class("compact")
    small = win.get_size_request()[0]
    try:
        for key in ["console", W.ALL, W.COOLING] + [d.id for d in win.devices]:
            win._select(key)
            page = win.content_page.get_child()
            assert isinstance(page, Gtk.ScrolledWindow), key
            assert page.measure(Gtk.Orientation.HORIZONTAL, -1)[0] <= small, key
            topbar = win.stack.get_parent().get_first_child()
            assert topbar.measure(Gtk.Orientation.HORIZONTAL, -1)[0] <= small, key
    finally:
        win.remove_css_class("compact")


def test_wheel_over_a_slider_scrolls_the_page(window, fresh_state):
    from gi.repository import Gtk
    W, win = window
    win._select(W.ALL)
    found = []

    def walk(w):
        if isinstance(w, Gtk.Scale):
            ctrls = w.observe_controllers()
            found.append([c for c in (ctrls.get_item(i) for i in range(ctrls.get_n_items()))
                          if isinstance(c, Gtk.EventControllerScroll)])
        c = w.get_first_child()
        while c is not None:
            walk(c)
            c = c.get_next_sibling()
    walk(win.content_page.get_child())
    assert len(found) == 2 and not any(found)            # Speed and Brightness


def test_wrap_layout_adds_lines_when_narrow():
    from gi.repository import Gtk
    from luxwave.ui import layouts
    kids = [Gtk.Box(width_request=100, height_request=20) for _ in range(4)]
    b = layouts.box(layouts.WrapLayout(10, 5), *kids)
    tall = lambda w: b.measure(Gtk.Orientation.VERTICAL, w)[0]  # noqa: E731
    assert (tall(430), tall(429), tall(100)) == (20, 45, 95)
