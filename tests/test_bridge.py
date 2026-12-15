from types import SimpleNamespace as NS

import pytest

pytest.importorskip("openrgb")
from openrgb.utils import ModeColors, ModeFlags  # noqa: E402

from luxwave.drivers import openrgb_bridge as br  # noqa: E402
from luxwave.drivers.base import State  # noqa: E402


def mode(id, name, color_mode=ModeColors.PER_LED, flags=ModeFlags.HAS_PER_LED_COLOR, colors_max=0, **kw):
    return NS(id=id, name=name, color_mode=color_mode, flags=flags, colors_max=colors_max, colors_min=1,
              colors=[], brightness=0, brightness_min=kw.get("bmin"), brightness_max=kw.get("bmax"),
              speed=0, speed_min=0, speed_max=kw.get("smax"),
              pack=lambda version, name=name: name.encode())


def fake_dev(**kw):
    modes = [mode(0, "Direct"), mode(1, "Off", ModeColors.NONE, ModeFlags(0)), mode(2, "Static"),
             mode(3, "Breathing", ModeColors.MODE_SPECIFIC,
                  ModeFlags.HAS_MODE_SPECIFIC_COLOR | ModeFlags.HAS_SPEED, colors_max=2, smax=4),
             mode(4, "Rainbow Wave", ModeColors.NONE, ModeFlags.HAS_SPEED | ModeFlags.HAS_BRIGHTNESS,
                  smax=10, bmin=0, bmax=100)]
    sent = []
    comms = NS(_protocol_version=4, send_header=lambda *a: sent.append(("hdr", a)),
               send_data=lambda d: sent.append(("data", d)))
    dev = NS(id=7, name=kw.get("name", "ENE DRAM"), modes=modes, leds=[0] * 8, active_mode=4, comms=comms,
             type=NS(name=kw.get("type", "DRAM")),
             metadata=NS(serial=kw.get("serial", ""), location=kw.get("location", "I2C: /dev/i2c-3, address 0x71"),
                         vendor="ENE"))
    dev.set_color = lambda c, fast=False: sent.append(("color", (c.red, c.green, c.blue), dev.modes[dev.active_mode].name))
    return dev, sent


def test_identity_effects_and_names():
    dev, _ = fake_dev()
    d = br.OpenRGBDevice(dev, service=None)
    assert d.id == "openrgb:ENE DRAM:address 0x71"         # bus number dropped (it changes between boots)
    assert d.name == "RAM stick" and "OpenRGB" in d.vendor
    assert {"static", "off", "breathing", "rainbow"} <= set(d.effects)
    kb, _ = fake_dev(name="Huntsman", type="KEYBOARD", serial="SER1")
    k = br.OpenRGBDevice(kb, None)
    assert k.id == "openrgb:Huntsman:SER1" and k.icon == "input-keyboard-symbolic"


def test_static_sends_mode_then_color_even_if_cache_was_stale():
    """Regression: colors were silently dropped when the cached mode didn't take colors."""
    dev, sent = fake_dev()
    d = br.OpenRGBDevice(dev, None)
    for effect in ("rainbow", "static", "off", "static"):
        d.apply(State(effect=effect, colors=["#0000ff"]))
    colors = [s for s in sent if s[0] == "color"]
    assert colors[-1] == ("color", (0, 0, 255), "Static")


def test_mode_specific_colors_speed_and_brightness():
    dev, sent = fake_dev()
    d = br.OpenRGBDevice(dev, None)
    calls = []
    d._send = lambda m, c: calls.append((m, c))
    d.apply(State(effect="breathing", colors=["#ff0000", "#00ff00", "#0000ff"], speed=4))
    m, c = calls[-1]
    assert m.name == "Breathing" and c is None and len(m.colors) == 2 and m.speed == 4
    d.apply(State(effect="rainbow", brightness=50, speed=2))
    m, _ = calls[-1]
    assert m.brightness == 50 and m.speed == 5


def test_retries_once_on_a_fresh_connection():
    dev, sent = fake_dev()
    fresh, fresh_sent = fake_dev()
    d = br.OpenRGBDevice(dev, NS(reconnect=lambda: NS(devices=[fresh])))

    def broken(*a):
        raise ConnectionError("timeout")
    dev.comms.send_header = broken
    d.apply(State(effect="static", colors=["#ff0000"]))
    assert d.dev is fresh and any(s[0] == "color" for s in fresh_sent)


def test_vidpid_lookup_for_non_hid():
    assert br._vidpid_for_location("I2C: /dev/i2c-3") is None


def test_no_blinking_stand_ins_soft_effects_instead():
    """Lightning used to fall back to OpenRGB's "Flashing" (a plain blink) and starlight to "Random Flicker"."""
    dev, sent = fake_dev()
    dev.modes += [mode(5, "Flashing"), mode(6, "Random Flicker")]
    d = br.OpenRGBDevice(dev, None)
    assert d.soft_effects == ["lightning", "starlight"]            # drawn by LuxWave in Direct mode
    painted = []
    dev.set_colors = lambda cols, fast=False: painted.append([(c.red, c.green, c.blue) for c in cols])
    st = State(effect="lightning", colors=["#4060ff"], speed=4)
    d.frame(st, 10.0)
    d.frame(st, 10.03)
    assert [s for s in sent if s[0] == "data"] == [("data", b"Direct")]   # switch to Direct once, then paint
    assert len(painted) == 2 and len(painted[0]) == 8
    d.apply(State(effect="static", colors=["#ffffff"]))
    d.frame(st, 11.0)
    assert [s[1] for s in sent if s[0] == "data"][-1] == b"Direct"     # after a hardware look, Direct again


def test_real_modes_win_over_soft():
    dev, _ = fake_dev(name="Huntsman", type="KEYBOARD")
    dev.modes.append(mode(5, "Starlight", ModeColors.MODE_SPECIFIC, ModeFlags.HAS_MODE_SPECIFIC_COLOR, colors_max=2))
    d = br.OpenRGBDevice(dev, None)
    assert "starlight" in d.effects and d.soft_effects == ["lightning"]
