import os

import pytest

from conftest import usb
from luxwave import cooling
from luxwave.drivers import ga2lcd, slinf

COOL = {"cpu.temp": 45.0, "gpu.temp": 40.0, "liquid.temp": 30.0}


def test_motherboard_is_the_default_and_hands_back():
    assert cooling.target("fan", {}, COOL) is None
    assert cooling.target("fan", {"mode": "motherboard"}, COOL) is None
    assert cooling.target("fan", {"mode": "nonsense"}, COOL) is None


def test_curves_follow_their_source():
    q = cooling.target("fan", {"mode": "quiet"}, COOL)
    p = cooling.target("fan", {"mode": "performance"}, COOL)
    assert q < p
    hot_liquid = cooling.target("fan", {"mode": "balanced", "source": "liquid"}, {**COOL, "liquid.temp": 80.0})
    assert hot_liquid > cooling.target("fan", {"mode": "balanced", "source": "liquid"}, COOL)


def test_safety_rules():
    assert cooling.target("fan", {"mode": "fixed", "duty": 5}, COOL) == cooling.FAN_FLOOR      # floor
    assert cooling.target("pump", {"mode": "fixed", "duty": 10}, COOL) == cooling.PUMP_FLOOR
    assert cooling.target("fan", {"mode": "quiet"}, {**COOL, "cpu.temp": 95.0}) == 100          # emergency
    assert cooling.target("fan", {"mode": "fixed", "duty": 40}, {"cpu.temp": None}) is None    # blind -> motherboard
    assert cooling.target("fan", {"mode": "balanced", "source": "gpu"}, {"cpu.temp": 50.0}) is None


def test_curve_interpolation_and_smoothing():
    pts = [(30, 20), (50, 40)]
    assert cooling.curve_duty(pts, 10) == 20 and cooling.curve_duty(pts, 40) == 30 and cooling.curve_duty(pts, 90) == 40
    s = cooling.Smoother(up=15, down=3)
    assert s("a", 40) == 40
    assert s("a", 80) == 55            # speeds up fast …
    assert s("a", 30) == 52            # … slows down gently
    assert s("a", 100) == 100          # full speed right away
    assert s("a", None) is None and s("a", 30) == 30


class FakeHub:
    def __init__(self, sent):
        self.sent = sent

    def send_feature_report(self, data):
        self.sent.append(bytes(data))

    def get_input_report(self, rid, n):
        return bytes([0xE0, 0x04, 0xDD, 0x04, 0xEC]) + bytes(60)

    def close(self):
        pass


def test_hub_fan_commands(monkeypatch):
    sent = []
    hub = slinf.SLInfinity(usb(0x0CF2, 0xA102))
    monkeypatch.setattr(hub, "_open", lambda: FakeHub(sent))
    monkeypatch.setattr(slinf.time, "sleep", lambda s: None)
    hub.set_cooling("1", 40)
    hub.set_cooling("3", None)
    assert [p[:4] for p in sent] == [bytes([0xE0, 0x10, 0x62, 0x10]), bytes([0xE0, 0x20, 0x00, 40]),
                                     bytes([0xE0, 0x10, 0x62, 0x44])]
    # Exactly what L-Connect sends per port: 11 22 44 88 = back to the motherboard, 10 20 40 80 = manual
    for port, back, manual in [("1", 0x11, 0x10), ("2", 0x22, 0x20), ("3", 0x44, 0x40), ("4", 0x88, 0x80)]:
        sent.clear()
        hub.set_cooling(port, None)
        hub.set_cooling(port, 50)
        assert [p[3] for p in sent if p[1:3] == bytes([0x10, 0x62])] == [back, manual]
    assert hub.read_cooling() == {"fan1.rpm": 1245, "fan2.rpm": 1260, "fan3.rpm": 0, "fan4.rpm": 0}


def test_pump_commands_and_status(tmp_path, monkeypatch):
    rd, wr = os.pipe()                                       # fake hidraw: we read what the "device" replies
    out = tmp_path / "out"
    out.write_bytes(b"")
    monkeypatch.setattr(ga2lcd, "_hidraw", lambda: str(out))
    d = ga2lcd.GalahadLCD(usb(0x0416, 0x7395))
    d.set_cooling("pump", 60)
    d.set_cooling("pump", None)
    data = out.read_bytes()
    assert data[:8] == bytes([0x01, 0x8A, 0, 0, 0, 2, 0, 60])                 # ours, 60 %
    assert data[64:72] == bytes([0x01, 0x8A, 0, 0, 0, 2, 1, 60])              # motherboard
    d.close()
    d._fd = rd
    monkeypatch.setattr(d, "_message", lambda cmd, payload=b"": os.write(
        wr, bytes([0x01, 0x81, 0, 0, 0, 7, 0, 0, 0x0D, 0xD4, 0x01, 0x22, 0x06])))
    assert d.read_cooling() == {"pump.rpm": 3540, "liquid.temp": 34.6}       # 0x22 = 34 °C, 6 tenths
    os.close(rd)
    os.close(wr)
    d._fd = None


def test_new_sensors_reach_themes():
    from luxwave.themes import flat_values
    v = flat_values({"cpu_temp": 50, "hw": {"pump.rpm": 2400, "liquid.temp": 29.0, "fan1.rpm": 900}})
    assert v["pump.rpm"] == 2400 and v["liquid.temp"] == 29.0 and v["fan1.rpm"] == 900


@pytest.mark.parametrize("kind", ["fan", "pump"])
def test_every_preset_exists(kind):
    for mode in ("quiet", "balanced", "performance"):
        assert cooling.target(kind, {"mode": mode}, COOL) is not None


def test_custom_curve_uses_the_users_points_with_safety():
    cfg = {"mode": "custom", "points": [[30, 10], [60, 50], [80, 90]]}
    assert cooling.target("fan", cfg, {**COOL, "cpu.temp": 60.0}) == 50
    assert cooling.target("fan", cfg, {**COOL, "cpu.temp": 30.0}) == cooling.FAN_FLOOR     # floor still applies
    assert cooling.target("fan", cfg, {**COOL, "cpu.temp": 92.0}) == 100                   # emergency still applies
    assert cooling.points("fan", {"mode": "custom", "points": [[50, 40]]}) == cooling.CURVES["fan"]["balanced"]


def test_coolant_decode_matches_the_coolers_screen():
    # Real 0x7395 replies whose screen showed 21.6 °C and 25.1 °C (FanControl.LianLi protocol notes),
    # and one read from our own cooler (33.0 °C; the old u16/10 decode said 28.9).
    assert ga2lcd.parse_status(bytes.fromhex("00000b5e011506")) == {"pump.rpm": 2910, "liquid.temp": 21.6}
    assert ga2lcd.parse_status(bytes.fromhex("00000dd4011901")) == {"pump.rpm": 3540, "liquid.temp": 25.1}
    assert ga2lcd.parse_status(bytes.fromhex("00000dd4012100"))["liquid.temp"] == 33.0
    assert ga2lcd.parse_status(bytes.fromhex("00000dd4002100")) == {"pump.rpm": 3540}   # no reading: no value
