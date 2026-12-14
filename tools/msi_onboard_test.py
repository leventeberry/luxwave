#!/usr/bin/env python3
"""Experiment: MSI 761 settings block with onboard LED rows ENABLED.

Builds the same 290-byte block OpenRGB sends (feature report 0x50), sets every
header to hardware Color wave (rainbow), and — unlike OpenRGB — also turns the
6 onboard rows on. Save byte stays 0, so nothing is written to flash; a full
power-off restores the chip.

Usage:
  .venv/bin/python tools/msi_onboard_test.py           # print the block only
  .venv/bin/python tools/msi_onboard_test.py --send    # send it
Run while OpenRGB is NOT running.
"""
import sys

import hid

VID, PID = 0x0DB0, 0x0076
SIZE = 290

ACTIVE = bytes.fromhex("09 ff 00 00 00 ff 00 00 00 ff ff ff ff 03 15 78".replace(" ", ""))
PIPE_ON = bytes.fromhex("09ff000000ff000000ffffffff03951e")
ROW_OFF = bytes([0x09] + [0x00] * 13 + [0x94, 0x1E])

# OpenRGB's initial_setup_array (copied there from the SignalRGB plugin).
TEMPLATE = (
    bytes([0x50])
    + ACTIVE * 4                                   # JARGB1, JARGB2, JARGB3, JAF
    + PIPE_ON + ROW_OFF + PIPE_ON + ROW_OFF + ROW_OFF   # JPIPE1..5
    + PIPE_ON + ROW_OFF                            # JRGB1, JRGB2
    + ROW_OFF * 6                                  # Onboard1..6  (OpenRGB: all off)
    + bytes.fromhex("09ff000000ff000000ffffffff03951e")  # "select all?"
    + bytes([0x00])                                # save flag
)
assert len(TEMPLATE) == SIZE, len(TEMPLATE)

COLOR_WAVE = 0x01
RAINBOW_OPT2 = 0x15        # rainbow colors, brightness 5 (max), speed 1


def row_offset(index):
    return 1 + index * 16


def build():
    data = bytearray(TEMPLATE)
    # Headers JARGB1-3, JAF (rows 0-3): Color wave rainbow, like OpenRGB's SetMode.
    for i in range(4):
        o = row_offset(i)
        data[o] = COLOR_WAVE
        data[o + 13] = 0x00
        data[o + 14] = RAINBOW_OPT2
    # Onboard1..6 (rows 11-16): enable with the same effect.
    for i in range(11, 17):
        o = row_offset(i)
        data[o:o + 16] = PIPE_ON
        data[o] = COLOR_WAVE
        data[o + 13] = 0x00
        data[o + 14] = 0x80 | RAINBOW_OPT2      # 0x95: high bit set like OpenRGB's "active" rows
    if "--static" in sys.argv:
        # Unmistakable test: headers static red, onboard static blue.
        # Static = 0x02; opt2 0x20 = use our colors (not rainbow), 0x14 = max brightness.
        for i in range(4):
            o = row_offset(i)
            data[o] = 0x02
            data[o + 1:o + 4] = bytes([0xFF, 0x00, 0x00])
            data[o + 14] = 0x34
        for i in range(11, 17):
            o = row_offset(i)
            data[o] = 0x02
            data[o + 1:o + 4] = bytes([0x00, 0xFF, 0x00])
            data[o + 14] = 0x80 | 0x34
    data[-1] = 0x00                              # never save to flash
    return bytes(data)


def main():
    data = build()
    names = ["JARGB 1", "JARGB 2", "JARGB 3", "JAF", "JPIPE1", "JPIPE2", "JPIPE3", "JPIPE4",
             "JPIPE5", "JRGB1", "JRGB2", "Onboard1", "Onboard2", "Onboard3", "Onboard4",
             "Onboard5", "Onboard6", "Select all?"]
    for i, n in enumerate(names):
        print(f"{n:<12}", data[row_offset(i):row_offset(i) + 16].hex(" "))
    print("save flag:", data[-1])
    if "--send" not in sys.argv:
        print("\n(dry run — add --send to send)")
        return
    dev = hid.device()
    dev.open(VID, PID)
    n = dev.send_feature_report(data)
    dev.close()
    print(f"\nsent {n} bytes")


if __name__ == "__main__":
    main()
