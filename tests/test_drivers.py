"""Native drivers, checked byte by byte against fake hardware that records what would be sent."""
import os

import pytest

from conftest import usb
from luxwave.drivers import DRIVERS, ga2lcd, msi761, slinf, strimer
from luxwave.drivers.base import State


class FakeHid:
    """Stands in for hid.device(): records every report."""
    sent = []

    def __init__(self):
        self.reports = FakeHid.sent

    def open(self, *a):
        pass

    def open_path(self, p):
        pass

    def close(self):
        pass

    def write(self, data):
        self.reports.append(("out", bytes(data)))
        return len(data)

    def read(self, n, timeout_ms=0):
        return []

    def send_feature_report(self, data):
        self.reports.append(("feature", bytes(data)))
        return len(data)


@pytest.fixture
def fake_hid(monkeypatch):
    FakeHid.sent = []
    for mod in (msi761, slinf):
        monkeypatch.setattr(mod.hid, "device", FakeHid)
    monkeypatch.setattr(slinf.hid, "enumerate", lambda v, p: [{"usage_page": 0xFF72, "path": b"x"}])
    monkeypatch.setattr(slinf.time, "sleep", lambda s: None)
    return FakeHid.sent


def test_registry_ids_are_unique_and_matchable():
    assert len({D.driver for D in DRIVERS}) == len(DRIVERS)
    from luxwave.drivers.base import Device
    for D in DRIVERS:
        assert (D.usb_id or D.match.__func__ is not Device.match.__func__) and D.name and D.vendor


# ---- MSI 761 ------------------------------------------------------------------------------------

def test_msi_block_layout():
    d = msi761.MSI761(usb(0x0DB0, 0x0076), {"name": "MS-7E49"})
    assert d.status == "verified"
    blk = d.block(State(effect="static", colors=["#ff0000"], brightness=100, speed=4))
    assert len(blk) == 290 and blk[0] == 0x50 and blk[-1] == 0      # save flag never set
    row17 = blk[1 + 17 * 16: 1 + 18 * 16]
    assert row17[0] == msi761.HW_MODE["static"]
    assert row17[1:4] == bytes([255, 0, 0])
    assert row17[14] & 0x80 and row17[14] & 0x20                    # sync + user colors
    assert (row17[14] >> 2) & 0x7 == 5 and row17[14] & 0x3 == 2      # max brightness, fastest speed
    for i in (0, 1, 2):                                             # ARGB headers follow row 17
        assert blk[1 + i * 16: 1 + (i + 1) * 16] == msi761.FOLLOW


def test_msi_unknown_board_is_experimental_and_falls_back():
    d = msi761.MSI761(usb(0x0DB0, 0x0076), {"name": "MS-0000"})
    assert d.status == "experimental"
    blk = d.block(State(effect="tunnel"))                           # unsupported -> rainbow
    assert blk[1 + 17 * 16] == msi761.HW_MODE["rainbow"]


def test_msi_apply_sends_init_then_block(fake_hid):
    msi761.MSI761(usb(0x0DB0, 0x0076), {}).apply(State(effect="off"))
    kinds = [k for k, _ in fake_hid]
    assert kinds[-1] == "feature" and fake_hid[-1][1][0] == 0x50
    assert any(r[1] == 0x84 for k, r in fake_hid if k == "out")


# ---- SL-Infinity hub -----------------------------------------------------------------------------

def test_hub_colors_are_rbg_and_reports_sized(fake_hid):
    hub = slinf.SLInfinity(usb(0x0CF2, 0xA102))
    hub.apply(State(effect="static", colors=["#ff0000", "#00ff00"]))
    colors = [r for k, r in fake_hid if k == "out"]
    assert len(colors) == 8 and all(len(r) == 353 for r in colors)
    first = colors[0]                      # channel 7 (outer ring, port 4)
    assert first[:2] == bytes([0xE0, 0x37])
    assert first[2:5] == bytes([255, 0, 0])                 # red -> R,B,G
    assert first[2 + 12 * 3: 5 + 12 * 3] == bytes([0, 0, 255])  # next fan green -> R,B,G = 0,0,255
    feats = [r for k, r in fake_hid if k == "feature"]
    assert all(len(r) == 7 for r in feats)
    assert feats[0][:3] == bytes([0xE0, 0x50, 0x01]) and feats[-1][:3] == bytes([0xE0, 0x60, 0x00])


def test_hub_brightness_steps_and_fan_counts():
    assert slinf._brightness(100) == 0 and slinf._brightness(50) == 2 and slinf._brightness(1) == 8
    hub = slinf.SLInfinity(usb(0x0CF2, 0xA102))
    hub.options["fans_port1"] = 2
    assert hub.describe() == "14 fan slots on 4 ports"


# ---- Strimer -------------------------------------------------------------------------------------

class FakeUsb:
    def __init__(self):
        self.packets = []

    def is_kernel_driver_active(self, i):
        return False

    def get_active_configuration(self):
        return True

    def write(self, ep, data, timeout=0):
        self.packets.append(bytes(data))


def test_strimer_needs_ids():
    s = strimer.StrimerWireless(usb(0x0416, 0x8040))
    assert not s.ready() and "pairing" in s.describe()
    with pytest.raises(RuntimeError):
        s.apply(State(effect="static"))
    s.options.update(tx_id="zz", rx_id="00")
    assert not s.ready()


def test_strimer_static_packets(monkeypatch):
    dev = FakeUsb()
    monkeypatch.setattr(strimer.usb.core, "find", lambda **kw: dev)
    monkeypatch.setattr(strimer.usb.util, "dispose_resources", lambda d: None)
    monkeypatch.setattr(strimer.time, "sleep", lambda s: None)
    s = strimer.StrimerWireless(usb(0x0416, 0x8040))
    s.options.update(tx_id="12200217c2881970", rx_id="e0cf1672ab3c")
    s.apply(State(effect="static", colors=["#0000ff"]))
    assert len(dev.packets) == 20 * 8 and all(len(p) == 64 for p in dev.packets)
    color = dev.packets[4]
    assert bytes.fromhex("12200217c2881970e0cf1672ab3c") in color
    assert bytes.fromhex("f70000fe") in color          # blue, capped at 0xfe


# ---- Galahad II ring -----------------------------------------------------------------------------

@pytest.fixture
def ring(tmp_path, monkeypatch):
    node = tmp_path / "hidraw"
    node.write_bytes(b"")
    monkeypatch.setattr(ga2lcd, "_hidraw", lambda: str(node))
    d = ga2lcd.GalahadLCD(usb(0x0416, 0x7395))
    yield d, node
    d.close()


def test_ring_report_bytes(ring):
    d, node = ring
    d.apply(State(effect="static", colors=["#ff0000"]))
    rep = node.read_bytes()
    assert len(rep) == 64 and rep[:2] == bytes([0x01, 0x83])
    assert int.from_bytes(rep[2:6], "big") == 19
    assert rep[6:13] == bytes([0, 3, 4, 0, 255, 0, 0])


def test_ring_off_is_dark(ring):
    d, node = ring
    d.apply(State(effect="off"))
    rep = node.read_bytes()
    assert rep[8] == 0 and rep[10:22] == bytes(12)          # brightness step 0, all colors black


@pytest.mark.parametrize("effect,code", sorted(ga2lcd.HW_EFFECT.items()))
def test_ring_hardware_effects(effect, code):
    d = ga2lcd.GalahadLCD(usb(0x0416, 0x7395))
    p = d.payload(State(effect=effect, colors=["#ff0000", "#0000ff"], speed=3, brightness=50))
    assert len(p) == 19 and p[1] == code and p[2] == 2               # 50 % = step 2
    assert p[3] == (0 if effect == "static" else 3)                  # speed step (static has none)
    assert p[4:16] == bytes([255, 0, 0, 0, 0, 255] * 2)              # 4 color slots, cycling the chosen colors
    assert p[16] == (1 if effect == "rainbow" else 0)


def test_ring_brightness_steps():
    d = ga2lcd.GalahadLCD(usb(0x0416, 0x7395))
    steps = [d.payload(State(effect="static", brightness=b))[2] for b in (100, 75, 50, 25, 5, 0)]
    assert steps == [4, 3, 2, 1, 1, 0]                               # dim but never off unless 0 %


def test_ring_reopens_after_error(ring, monkeypatch):
    d, node = ring
    d.apply(State(effect="static"))
    os.close(d._fd)                        # simulate unplug: the old handle is dead
    d.apply(State(effect="static"))        # reopens once instead of failing
    os.fstat(d._fd)                        # a fresh, working handle
    assert node.read_bytes()[:2] == bytes([0x01, 0x83])


def test_hid_uses_the_kernel_hidraw_backend():
    """pip's `hid` module talks libusb (steals the device from the kernel); we must use hidraw."""
    from luxwave.drivers._hid import hid
    assert b"libusb_init" not in open(hid.__file__, "rb").read()


@pytest.fixture
def strimer_dev(monkeypatch):
    dev = FakeUsb()
    monkeypatch.setattr(strimer.usb.core, "find", lambda **kw: dev)
    monkeypatch.setattr(strimer.usb.util, "dispose_resources", lambda d: None)
    monkeypatch.setattr(strimer.time, "sleep", lambda s: None)
    s = strimer.StrimerWireless(usb(0x0416, 0x8040))
    s.options.update(tx_id="12200217c2881970", rx_id="e0cf1672ab3c")
    return s, dev


def test_strimer_has_every_captured_effect():
    data = strimer._effects()
    assert len(data) == 26 and set(strimer.EFFECT_NAMES.values()) == set(data)
    from luxwave.drivers.base import EFFECTS
    assert all(e in EFFECTS for e in strimer.StrimerWireless.effects)


@pytest.mark.parametrize("effect", sorted(strimer.EFFECT_NAMES))
def test_strimer_effect_messages_reassemble(strimer_dev, effect):
    s, dev = strimer_dev
    header, body = s.message(State(effect=effect, speed=3))
    assert header == bytes.fromhex(strimer._effects()[strimer.EFFECT_NAMES[effect]]["header"])  # speed 3 = as captured
    assert int.from_bytes(header[:4], "big") == len(body)
    s.apply(State(effect=effect, speed=3))
    burst = dev.packets[:len(dev.packets) // 20]
    chunks = len(burst) // 4
    assert chunks == 1 + -(-len(body) // strimer.CHUNK)
    data = b""
    for i in range(1, chunks):                                      # rebuild the body from the radio packets
        p = burst[4 * i: 4 * i + 4]
        assert p[0][22:24] == bytes([i, chunks])
        data += p[0][24:] + b"".join(x[4:] for x in p[1:])
    assert data[:len(body)] == body and not data[len(body):].strip(b"\0")


def test_strimer_speed_changes_only_the_delay_byte():
    s = strimer.StrimerWireless(usb(0x0416, 0x8040))
    slow, fast = s.message(State(effect="meteor", speed=0)), s.message(State(effect="meteor", speed=4))
    assert slow[1] == fast[1] and slow[0][:13] == fast[0][:13]
    assert slow[0][13] == 0x69 and fast[0][13] == 0x2d                # matches L-Connect's 0% / 100% (capture l15)
