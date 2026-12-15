"""Experimental fan control for the other Uni Hubs: L-Connect's exact bytes, RPM, and opt-in only."""
from urllib.parse import parse_qs, urlparse

import pytest

from conftest import usb
from luxwave import report
from luxwave.drivers import DRIVERS, slinf, unihub
from luxwave.engine import cooling_devices


class FakeDev:
    def __init__(self, sent, rpm_report=b""):
        self.sent, self.rpm_report = sent, rpm_report

    def send_feature_report(self, data):
        self.sent.append(bytes(data))

    def write(self, data):                       # fan control must never go out as an output report
        raise AssertionError("output report")

    def get_input_report(self, rid, n):
        return self.rpm_report

    def close(self):
        pass


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch):
    monkeypatch.setattr(unihub.time, "sleep", lambda s: None)


@pytest.mark.parametrize("pid,reg,floored", [
    (0xA100, 0x31, False), (0xA101, 0x42, False), (0xA106, 0x31, False),     # first generation: duty as-is
    (0xA103, 0x62, True), (0xA104, 0x62, True), (0xA105, 0x62, True), (0x5254, 0x62, True),   # at least 10
])
def test_fan_bytes_match_l_connect(monkeypatch, pid, reg, floored):
    sent = []
    hub = unihub.UniHubFans(usb(0x0CF2, pid))
    monkeypatch.setattr(hub, "_open", lambda: FakeDev(sent))
    hub.set_cooling("2", 100)
    hub.set_cooling("3", 5)
    hub.set_cooling("4", None)
    assert [p[:4] for p in sent] == [
        bytes([0xE0, 0x10, reg, 0x20]), bytes([0xE0, 0x21, 0x00, 100]),
        bytes([0xE0, 0x10, reg, 0x40]), bytes([0xE0, 0x22, 0x00, 10 if floored else 5]),
        bytes([0xE0, 0x10, reg, 0x88])]                     # port 4 back to the motherboard
    assert all(len(p) == 7 for p in sent)                    # padded feature reports, like the SL-Infinity


def test_rpm_offsets_and_garbage(monkeypatch):
    v1 = unihub.UniHubFans(usb(0x0CF2, 0xA100))      # RPM from byte 1
    v2 = unihub.UniHubFans(usb(0x0CF2, 0xA103))      # RPM from byte 2
    sent = []
    monkeypatch.setattr(v1, "_open", lambda: FakeDev(sent, bytes([0xE0, 0x04, 0xB0, 0x04, 0xB1]) + bytes(60)))
    monkeypatch.setattr(v2, "_open", lambda: FakeDev(sent, bytes([0xE0, 0x00, 0x03, 0x20]) + bytes(61)))
    assert v1.read_cooling() == {"huba100.fan1.rpm": 1200, "huba100.fan2.rpm": 1201,
                                 "huba100.fan3.rpm": 0, "huba100.fan4.rpm": 0}
    assert v2.read_cooling()["huba103.fan1.rpm"] == 800
    assert sent[0][:3] == bytes([0xE0, 0x50, 0x00])           # ask for fresh RPM first
    monkeypatch.setattr(v1, "_open", lambda: FakeDev(sent, bytes([0xE0, 0xC3, 0x50]) + bytes(62)))
    assert v1.read_cooling()["huba100.fan1.rpm"] == 1200      # ~50000 rpm is a stale buffer: keep the last value


def test_matches_only_the_other_hubs():
    for pid in unihub.MODELS:
        assert [D for D in DRIVERS if D.match(usb(0x0CF2, pid), {})] == [unihub.UniHubFans]
    assert [D for D in DRIVERS if D.match(usb(0x0CF2, 0xA102), {})] == [slinf.SLInfinity]
    assert not unihub.UniHubFans.match(usb(0x0CF2, 0x7750), {})   # original Uni Hub isn't HID
    hub = unihub.UniHubFans(usb(0x0CF2, 0xA103))
    assert hub.vendor == "Lian Li Uni Hub SL V2" and not hub.lighting and not hub.screen
    assert hub.openrgb_detectors == []                              # OpenRGB keeps doing its lighting


def test_engine_leaves_experimental_hubs_alone_until_opted_in():
    verified = slinf.SLInfinity(usb(0x0CF2, 0xA102))
    exp = unihub.UniHubFans(usb(0x0CF2, 0xA103))
    assert cooling_devices([verified, exp], {}) == [verified]
    assert cooling_devices([verified, exp], {"experimental_ok": [exp.id]}) == [verified, exp]


def test_device_report_is_prefilled_and_private():
    hub = unihub.UniHubFans(usb(0x0CF2, 0xA104, product="SERIAL-SHOULD-NOT-MATTER"))
    q = parse_qs(urlparse(report.device_report_url(hub)).query)
    assert q["title"] == ["Device report: Lian Li Uni Hub AL V2 (0cf2:a104)"]
    body = q["body"][0]
    assert "FanControl.LianLi" in body and "Hand all back to motherboard" in body
