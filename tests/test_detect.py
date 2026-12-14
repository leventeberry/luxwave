import os

from luxwave import detect, report
from luxwave.detect import Unsupported


def make_usb(root, name, vid, pid, product="", cls=None, hid_desc=None, devclass="00"):
    d = os.path.join(root, name)
    os.makedirs(d)
    for k, v in {"idVendor": f"{vid:04x}", "idProduct": f"{pid:04x}", "manufacturer": "Acme",
                 "product": product, "bcdDevice": "0100", "bDeviceClass": devclass}.items():
        open(os.path.join(d, k), "w").write(v + "\n")
    if cls is not None:
        iface = os.path.join(d, f"{name}:1.0")
        os.makedirs(os.path.join(iface, "0003:X.0001"))
        open(os.path.join(iface, "bInterfaceClass"), "w").write(cls)
        if hid_desc:
            open(os.path.join(iface, "0003:X.0001", "report_descriptor"), "wb").write(hid_desc)


def test_scan_sorts_devices(tmp_path, monkeypatch):
    root = str(tmp_path)
    make_usb(root, "1-1", 0x0CF2, 0xA102, "hub", "03")                       # supported (fan hub)
    make_usb(root, "1-2", 0x1B1C, 0x9999, "Corsair thing", "03", bytes([0x06, 0x00, 0xFF]))  # vendor HID
    make_usb(root, "1-3", 0x046D, 0x0B1F, "Headset", "01")                    # audio: skipped
    make_usb(root, "1-4", 0x0416, 0x8041, "Receiver", "ff")                   # ignored part of a kit
    make_usb(root, "1-5", 0x1D6B, 0x0002, "Root hub", devclass="09")          # hubs skipped
    make_usb(root, "1-6", 0x046D, 0xC000, "Known", "03")                      # OpenRGB rule
    rules = tmp_path / "60-openrgb.rules"
    rules.write_text('SUBSYSTEMS=="usb", ATTRS{idVendor}=="046d", ATTRS{idProduct}=="c000", TAG+="uaccess", '
                     'TAG+="Logitech_G_Thing"\n')
    monkeypatch.setattr(detect, "SYS_USB", root)
    monkeypatch.setattr(detect, "OPENRGB_RULES", [str(rules)])
    devices, unsupported, _ = detect.scan()
    assert [d.driver for d in devices] == ["slinf"]
    names = {u.usb.ids: (u.reason, u.openrgb_name) for u in unsupported}
    assert set(names) == {"1b1c:9999", "046d:c000"}
    assert names["046d:c000"][1] == "Logitech G Thing"
    assert "Corsair" in names["1b1c:9999"][0]


def test_support_report_is_private_and_complete(tmp_path, monkeypatch):
    make_usb(str(tmp_path), "1-1", 0x1B1C, 0x1234, "Lights", "03", bytes([0x06, 0x00, 0xFF, 0x09]))
    monkeypatch.setattr(detect, "SYS_USB", str(tmp_path))
    u = Unsupported(detect.usb_devices()[0], "Possible RGB controller")
    text = report.build(u, {"vendor": "MSI", "name": "Board"})
    assert "1b1c:1234" in text and "0600ff09" in text and "serial" not in text.lower()
    url = report.issue_url(u, text)
    assert url.startswith("https://github.com/") and "labels=device-request" in url
