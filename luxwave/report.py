"""Build a privacy-safe "please support this device" report (no serial numbers, no personal data)."""
import platform
import urllib.parse

from . import REPO


def build(unsupported, board):
    u = unsupported.usb
    lines = [
        f"### Support request: {u.manufacturer or 'Unknown'} {u.product or ''} ({u.ids})".strip(),
        "",
        f"- USB ID: `{u.ids}`  (bcdDevice {u.bcd})",
        f"- Manufacturer string: {u.manufacturer or '—'}",
        f"- Product string: {u.product or '—'}",
        f"- Detected as: {unsupported.reason}" + (f" — OpenRGB name: {unsupported.openrgb_name}" if unsupported.openrgb_name else ""),
        f"- Interface classes: {', '.join(f'0x{c:02x}' for c in u.interfaces) or '—'}",
        f"- Motherboard: {board.get('vendor', '')} {board.get('name', '')}",
        f"- Kernel: {platform.release()}",
        "",
        "HID report descriptors:",
    ]
    lines += [f"```\n{d}\n```" for d in u.hid_descriptors] or ["(none)"]
    lines += [
        "",
        "What does this device light up? (fans, strips, keyboard…): ",
        "",
        "_If you also use Windows, USB captures of the vendor app make support much faster — see docs/WINDOWS-TODO.md._",
    ]
    return "\n".join(lines)


def issue_url(unsupported, text):
    u = unsupported.usb
    q = urllib.parse.urlencode({"title": f"Support request: {u.product or u.ids} ({u.ids})",
                                "body": text, "labels": "device-request"})
    return f"{REPO}/issues/new?{q}"
