import pytest

from conftest import usb
from luxwave.drivers.base import (BREATH_PERIOD, EFFECTS, Device, State, cap460, hex_to_rgb, scale,
                                  soft_color)


def test_cap460_limits_total_and_keeps_small_colors():
    assert cap460((10, 20, 30)) == (10, 20, 30)
    r, g, b = cap460((255, 255, 255))
    assert r + g + b <= 460 and r == g == b


def test_hex_and_scale():
    assert hex_to_rgb("#ff8000") == (255, 128, 0)
    assert hex_to_rgb("00ff00") == (0, 255, 0)
    assert scale((200, 100, 0), 50) == (100, 50, 0)


def test_state_colors_and_gamma():
    st = State(colors=["#ff0000", "#808080"])
    assert st.rgb() == [(255, 0, 0), (128, 128, 128)]
    led = st.led_rgb()
    assert led[0] == (255, 0, 0)               # pure colors stay pure
    assert led[1][0] < 128                     # mid grey is darker in linear light
    assert State(colors=[]).rgb() == [(255, 255, 255)]


def test_every_effect_has_label_and_flags():
    for key, (label, colors, speed) in EFFECTS.items():
        assert label and isinstance(colors, bool) and isinstance(speed, bool), key


class Two(Device):
    usb_id = (0x1234, 0x5678)
    effects = ["static", "breathing", "off"]


def test_pick_effect_falls_back():
    d = Two()
    assert d.pick_effect("breathing") == "breathing"
    assert d.pick_effect("meteor") == "breathing"      # first supported entry of FALLBACK
    assert Device().pick_effect("rainbow") == "static"


def test_match_by_usb_id():
    assert Two.match(usb(0x1234, 0x5678), {})
    assert not Two.match(usb(0x1234, 0x0001), {})
    assert not Device.match(usb(0x1234, 0x5678), {})   # base class matches nothing


def test_identity_and_describe():
    d = Two(usb(0x1234, 0x5678))
    assert d.id == "base:1234:5678"
    assert d.describe() == ""


@pytest.mark.parametrize("speed", range(5))
def test_soft_breathing_stays_in_range_and_breathes(speed):
    st = State(effect="breathing", colors=["#0000ff"], speed=speed)
    period = BREATH_PERIOD[speed]
    lo, hi = soft_color(st, 0.0), soft_color(st, period / 2)
    assert lo[2] < hi[2] <= 255 and lo[0] == lo[1] == 0


def test_soft_rainbow_changes_and_static_is_constant():
    st = State(effect="rainbow", speed=2)
    assert soft_color(st, 0) != soft_color(st, 3)
    st = State(effect="static", colors=["#ff0000"], brightness=50)
    assert soft_color(st, 0) == soft_color(st, 9) == (127, 0, 0)
