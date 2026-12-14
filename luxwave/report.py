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
        "_If you also use Windows, USB captures of the vendor app make support much faster — see docs/CAPTURING.md._",
    ]
    return "\n".join(lines)


def issue_url(unsupported, text):
    u = unsupported.usb
    q = urllib.parse.urlencode({"title": f"Support request: {u.product or u.ids} ({u.ids})",
                                "body": text, "labels": "device-request"})
    return f"{REPO}/issues/new?{q}"


def system_info(devices=(), errors=None):
    """For help requests: versions and what was detected. Device names only, never serial numbers."""
    import os
    from . import VERSION
    distro = ""
    try:
        for line in open("/etc/os-release"):
            if line.startswith("PRETTY_NAME="):
                distro = line.split("=", 1)[1].strip().strip('"')
    except OSError:
        pass
    lines = [f"- LuxWave {VERSION}", f"- OS: {distro or platform.system()} · kernel {platform.release()}",
             f"- Desktop: {os.environ.get('XDG_CURRENT_DESKTOP', '?')} · Python {platform.python_version()}",
             "- Devices: " + (", ".join(sorted({f'{d.name} ({d.driver})' for d in devices})) or "none found")]
    if errors:
        lines.append("- Errors: " + "; ".join(f"{k.split(':')[0]}: {v}" for k, v in errors.items()))
    return "\n".join(lines)


def help_url(kind, title, text):
    """kind 'question' -> GitHub Discussions Q&A; 'bug' -> a new issue. Both prefilled, nothing sent until submitted."""
    if kind == "question":
        q = urllib.parse.urlencode({"category": "q-a", "title": title, "body": text})
        return f"{REPO}/discussions/new?{q}"
    q = urllib.parse.urlencode({"title": title, "body": text, "labels": "bug"})
    return f"{REPO}/issues/new?{q}"


def device_report_url(device, devices=()):
    """'How did it work?' for an experimental device: a prefilled issue, nothing sent until submitted."""
    ids = device.usb.ids if device.usb else (device.vidpid or "?")
    checks = ["- [ ] LuxWave found the device"]
    if device.lighting:
        checks += ["- [ ] Colors are right", "- [ ] Effects look right (which ones didn't?)"]
    if device.cooling:
        checks += ["- [ ] Fixed 100% speeds the fans up, Fixed 30% slows them down",
                   "- [ ] A curve (e.g. Quiet) follows the temperature",
                   "- [ ] \"Hand all back to motherboard\" gives the speed back to the motherboard"]
    text = "\n".join([
        f"### Device report: {device.vendor or device.name} (`{ids}`)",
        "",
        f"- Driver: `{device.driver}` ({device.status})" + (f" — {device.credit}" if device.credit else ""),
        system_info(devices),
        "",
        "**What worked?** (tick what did)",
        *checks,
        "",
        "**What didn't, or looked wrong?**",
        "",
    ])
    q = urllib.parse.urlencode({"title": f"Device report: {device.vendor or device.name} ({ids})", "body": text})
    return f"{REPO}/issues/new?{q}"
