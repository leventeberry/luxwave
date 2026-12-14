#!/usr/bin/env python3
"""Set the Galahad II LCD screen brightness (from L-Connect capture l04).

Message `02 0c` = report ID 0x02 (1024 bytes), header `<len u32 BE> <chunk u24> <chunk len u16>`,
8-byte payload `04 <pct> 00 00 00 00 00 1e`. The device echoes it on the IN endpoint.

    ga2_screen.py 50        # 50% brightness
    ga2_screen.py 100 --dry
"""
import argparse, os, select, sys
sys.path.insert(0, os.path.dirname(__file__))
from ga2_ring import find_hidraw


def screen_report(pct):
    payload = bytes([0x04, pct, 0, 0, 0, 0, 0, 0x1E])
    msg = (bytes([0x02, 0x0C]) + len(payload).to_bytes(4, "big")
           + (0).to_bytes(3, "big") + len(payload).to_bytes(2, "big") + payload)
    return msg.ljust(1024, b"\0")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pct", type=int, help="brightness 0-100")
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()
    if not 0 <= a.pct <= 100:
        raise SystemExit("brightness must be 0-100")
    rep = screen_report(a.pct)
    print(rep[:24].hex(), f"... ({len(rep)} bytes)")
    if a.dry:
        return
    path = find_hidraw()
    fd = os.open(path, os.O_RDWR)
    try:
        os.write(fd, rep)
        print(f"sent to {path}")
        # look for the 02 0c echo for up to 1 s (status replies may come first)
        for _ in range(10):
            r, _, _ = select.select([fd], [], [], 0.1)
            if r:
                data = os.read(fd, 1024)
                if data[:2] == b"\x02\x0c":
                    print("echo:", data[:20].hex())
                    break
    finally:
        os.close(fd)


if __name__ == "__main__":
    main()
