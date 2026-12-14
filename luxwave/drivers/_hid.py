"""HID access always goes through the kernel's hidraw driver, the same on every distro.

pip's `hidapi` wheel ships two modules: `hid` (libusb backend: detaches the kernel driver and needs raw USB
access) and `hidraw` (kernel hidraw backend). Distro packages such as Arch's python-hidapi build `hid`
against hidraw. So: prefer `hidraw`, fall back to `hid`.
"""
try:
    import hidraw as hid  # noqa: F401
except ImportError:
    import hid  # noqa: F401
