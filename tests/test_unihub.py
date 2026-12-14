"""Experimental fan control for the other Uni Hubs: exact bytes, and the engine only acts once opted in."""
from urllib.parse import parse_qs, urlparse

import pytest

from conftest import usb
from luxwave import report
from luxwave.drivers import DRIVERS, slinf, unihub
from luxwave.engine import cooling_devices


class FakeDev:
    def __init__(self, sent):
        self.sent = sent

    def write(self, data):
        self.sent.append(bytes(data))

    def close(self):
        pass


@pytest.mark.parametrize("pid,reg,full,quarter", [
    (0xA100, 0x31, 1900 // 19, (800 + 275) // 19),      # SL       (uni-sync: 800 + 11 * % / 19)
    (0xA101, 0x42, 1900 // 19, (800 + 275) // 19),      # AL
    (0xA103, 0x62, 2000 // 20, int(250 + 437.5) // 20),  # SL V2    (uni-sync: 250 + 17.5 * % / 20)
    (0xA104, 0x62, 2000 // 20, int(250 + 437.5) // 20),  # AL V2
    (0xA105, 0x62, 2000 // 20, int(250 + 437.5) // 20),  # SL V2 v0.5
])
def test_fan_bytes_match_uni_sync(monkeypatch, pid, reg, full, quarter):
    sent = []
    hub = unihub.UniHubFans(usb(0x0CF2, pid))
    monkeypatch.setattr(hub, "_open", lambda: FakeDev(sent))
    hub.set_cooling("2", 100)
    hub.set_cooling("3", 25)
    hub.set_cooling("4", None)
    assert sent == [bytes([0xE0, 0x10, reg, 0x20]), bytes([0xE0, 0x21, 0x00, full]),
                    bytes([0xE0, 0x10, reg, 0x40]), bytes([0xE0, 0x22, 0x00, quarter]),
                    bytes([0xE0, 0x10, reg, 0x88])]            # port 4 back to the motherboard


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
    assert "uni-sync" in body and "Hand all back to motherboard" in body
