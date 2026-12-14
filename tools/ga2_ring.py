#!/usr/bin/env python3
"""Set the Galahad II LCD pump-head ring to a static color (from L-Connect captures l01/l02).

The AIO's "bulk" endpoints are really HID interrupt endpoints: report ID 0x01 is 64 bytes,
so each `01 <cmd> <len u32 BE> <payload>` message is written as one 64-byte hidraw report.

    ga2_ring.py 00ff00            # green, 100%
    ga2_ring.py ff0000 --level 2  # red, 50%
    ga2_ring.py 00ff00 --dry      # print only
"""
import argparse, glob, os

LEVELS = {4: "100%", 3: "75%", 2: "50%"}


def find_hidraw():
    for h in glob.glob("/sys/class/hidraw/hidraw*"):
        with open(f"{h}/device/uevent") as f:
            if "00000416:00007395" in f.read():
                return "/dev/" + os.path.basename(h)
    raise SystemExit("Galahad II LCD (0416:7395) not found")


def ring_report(r, g, b, level=4):
    payload = bytes([0x00, 0x03, level, 0x00, r, g, b]) + bytes(12)  # 19 bytes, effect 03 = static
    msg = bytes([0x01, 0x83]) + len(payload).to_bytes(4, "big") + payload
    return msg.ljust(64, b"\0")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("rgb", help="hex color, e.g. 00ff00")
    ap.add_argument("--level", type=int, default=4, choices=LEVELS)
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()
    r, g, b = bytes.fromhex(a.rgb)
    if r + g + b > 460:  # Lian Li LED safety cap
        s = 460 / (r + g + b)
        r, g, b = int(r * s), int(g * s), int(b * s)
    rep = ring_report(r, g, b, a.level)
    print(rep.hex())
    if a.dry:
        return
    path = find_hidraw()
    fd = os.open(path, os.O_RDWR)
    try:
        os.write(fd, rep)
        print(f"sent to {path}")
    finally:
        os.close(fd)


if __name__ == "__main__":
    main()
