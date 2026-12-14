#!/usr/bin/env python3
"""Replay a 0x50 settings block captured from MSI Center (save flag forced to 0).

Usage: .venv/bin/python tools/msi_replay.py captures/filtered/m02-onboard-on.pcapng [index]
Run while OpenRGB is NOT running. Nothing is saved to the chip's flash.
"""
import struct
import sys

import hid

VID, PID = 0x0DB0, 0x0076


def blocks_0x50(path):
    d = open(path, "rb").read()
    i = 0
    while i + 12 <= len(d):
        t, L = struct.unpack_from("<II", d, i)
        if L < 12:
            break
        if t == 6:  # Enhanced Packet Block
            b = d[i + 8:i + L - 4]
            cap = struct.unpack_from("<I", b, 12)[0]
            pkt = b[20:20 + cap]
            hl = struct.unpack_from("<H", pkt, 0)[0]
            dev = struct.unpack_from("<H", pkt, 19)[0]
            pl = pkt[hl:]
            if dev == 1:
                for off in (0, 8):
                    p = pl[off:]
                    if len(p) >= 290 and p[0] == 0x50:
                        yield bytes(p[:290])
                        break
        i += L


def main():
    path = sys.argv[1]
    idx = int(sys.argv[2]) if len(sys.argv) > 2 else 0
    block = bytearray(list(blocks_0x50(path))[idx])
    block[289] = 0x00  # never save to flash
    for r in range(18):
        print(f"row{r:<2}", block[1 + r * 16:17 + r * 16].hex(" "))
    dev = hid.device()
    dev.open(VID, PID)
    n = dev.send_feature_report(bytes(block))
    dev.close()
    print("sent", n, "bytes, save flag 0")


if __name__ == "__main__":
    main()
