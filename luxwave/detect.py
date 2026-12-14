"""Find lighting hardware: USB scan (sysfs, no root), motherboard DMI, and unclaimed RGB candidates."""
import glob
import os
import re
from dataclasses import dataclass, field

from .drivers import DRIVERS

SYS_USB = "/sys/bus/usb/devices"
OPENRGB_RULES = ["/usr/lib/udev/rules.d/60-openrgb.rules", "/etc/udev/rules.d/60-openrgb.rules"]

# Vendors that make RGB controllers (used to flag unknown devices worth a support request).
RGB_VENDORS = {
    0x0416: "Winbond/Nuvoton (Lian Li)", 0x0CF2: "ENE", 0x0DB0: "MSI", 0x1B1C: "Corsair",
    0x1E71: "NZXT", 0x0B05: "ASUS", 0x048D: "ITE (Gigabyte/others)", 0x2516: "Cooler Master",
    0x264A: "Thermaltake", 0x1532: "Razer", 0x1038: "SteelSeries", 0x046D: "Logitech",
    0x3633: "Deepcool", 0x1A86: "QinHeng (generic RGB)", 0x34D3: "Lian Li", 0x1044: "Gigabyte",
    0x0951: "HyperX", 0x03F0: "HP/HyperX", 0x2F68: "Hyte", 0x1D50: "OpenMoko (DIY RGB)",
}


# Known non-lighting parts of supported kits.
IGNORE = {"0416:8041": "Lian Li SL V3 wireless receiver (unused by lighting)"}


def _read(path, default=""):
    try:
        with open(path) as f:
            return f.read().strip()
    except OSError:
        return default


@dataclass
class UsbDevice:
    vid: int
    pid: int
    manufacturer: str
    product: str
    bcd: str
    path: str
    interfaces: list = field(default_factory=list)      # bInterfaceClass ints
    hid_descriptors: list = field(default_factory=list)  # hex strings
    vendor_hid: bool = False                             # has a vendor-defined HID usage page

    @property
    def ids(self):
        return f"{self.vid:04x}:{self.pid:04x}"


def usb_devices():
    out = []
    for d in sorted(glob.glob(f"{SYS_USB}/*")):
        if ":" in os.path.basename(d) or not os.path.exists(f"{d}/idVendor"):
            continue
        dev = UsbDevice(int(_read(f"{d}/idVendor"), 16), int(_read(f"{d}/idProduct"), 16),
                        _read(f"{d}/manufacturer"), _read(f"{d}/product"), _read(f"{d}/bcdDevice"),
                        os.path.basename(d))
        if _read(f"{d}/bDeviceClass") == "09":
            continue  # USB hubs
        for iface in glob.glob(f"{d}/{os.path.basename(d)}:*"):
            cls = _read(f"{iface}/bInterfaceClass")
            if cls:
                dev.interfaces.append(int(cls, 16))
            for rd in glob.glob(f"{iface}/*/report_descriptor"):
                try:
                    raw = open(rd, "rb").read()
                except OSError:
                    continue
                dev.hid_descriptors.append(raw.hex())
                if len(raw) >= 3 and raw[0] == 0x06 and raw[2] == 0xFF:
                    dev.vendor_hid = True
        out.append(dev)
    return out


def board():
    base = "/sys/class/dmi/id"
    return {"vendor": _read(f"{base}/board_vendor"), "name": _read(f"{base}/board_name")}


def openrgb_known():
    """vid:pid -> name, from OpenRGB's udev rules if installed."""
    known = {}
    pat = re.compile(r'idVendor}=="([0-9a-fA-F]{4})".*idProduct}=="([0-9a-fA-F]{4})".*TAG\+="(?!uaccess)([^"]+)"')
    for path in OPENRGB_RULES:
        for line in _read(path).splitlines():
            m = pat.search(line)
            if m:
                known[f"{m[1].lower()}:{m[2].lower()}"] = m[3].replace("_", " ")
    return known


@dataclass
class Unsupported:
    usb: UsbDevice
    reason: str
    openrgb_name: str = ""


def scan():
    """Returns (devices, unsupported, board_info)."""
    b = board()
    devices, unsupported = [], []
    known = openrgb_known()
    for u in usb_devices():
        drivers = [D for D in DRIVERS if D.match(u, b)]   # one USB device can be several (ring + screen)
        if drivers:
            devices.extend(D(u, b) for D in drivers)
            continue
        name = known.get(u.ids)
        if u.ids in IGNORE:
            continue
        if name:
            unsupported.append(Unsupported(u, "Known RGB device (OpenRGB supports it)", name))
        elif 0x01 in u.interfaces:
            continue  # audio devices (e.g. onboard USB audio) are not lighting
        elif u.vid in RGB_VENDORS and (u.vendor_hid or 0xFF in u.interfaces):
            unsupported.append(Unsupported(u, f"Possible RGB controller ({RGB_VENDORS[u.vid]})"))
    return devices, unsupported, b


def start_bridge(native, spawn=True):
    """Start Luxwave's OpenRGB server, return (service, bridged devices). Slow (OpenRGB detection)."""
    from .drivers.openrgb_bridge import OpenRGBService, bridge_devices
    skip = {name for d in native for name in d.openrgb_detectors}
    service = OpenRGBService(skip)
    service.start(spawn=spawn)
    return service, bridge_devices(service)
