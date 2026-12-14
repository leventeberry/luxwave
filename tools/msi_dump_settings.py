#!/usr/bin/env python3
"""Read-only dump of the MSI Mystic Light 761 chip's settings block.

Reads HID feature report 0x51 (what OpenRGB's ReadSettings() requests) and
saves it, labelled row by row, so we can see the onboard LED (dragon) rows.
Sends nothing that changes the chip. Run while OpenRGB is NOT running.

Usage: .venv/bin/python tools/msi_dump_settings.py <label>
"""
import datetime
import pathlib
import sys

import hid

VID, PID = 0x0DB0, 0x0076
ROWS = ["JARGB 1", "JARGB 2", "JARGB 3", "JAF", "JPIPE1", "JPIPE2", "JPIPE3",
        "JPIPE4", "JPIPE5", "JRGB1", "JRGB2", "Onboard1", "Onboard2", "Onboard3",
        "Onboard4", "Onboard5", "Onboard6", "Select all?"]


def main():
    label = sys.argv[1] if len(sys.argv) > 1 else "dump"
    dev = hid.device()
    dev.open(VID, PID)
    data = bytes(dev.get_feature_report(0x51, 500))
    dev.close()

    lines = [f"# MSI 761 settings (report 0x51), {label}, {datetime.datetime.now():%Y-%m-%d %H:%M}",
             f"# {len(data)} bytes; header byte: {data[0]:02x}"]
    for i, name in enumerate(ROWS):
        row = data[1 + i * 16: 1 + (i + 1) * 16]
        lines.append(f"{name:<12} " + " ".join(f"{b:02x}" for b in row))
    rest = data[1 + len(ROWS) * 16:]
    lines.append("tail         " + " ".join(f"{b:02x}" for b in rest))

    out = pathlib.Path(__file__).resolve().parent.parent / "captures" / f"msi-settings-{label}.txt"
    out.write_text("\n".join(lines) + "\n")
    print("\n".join(lines))
    print(f"\nsaved {out}")


if __name__ == "__main__":
    main()
