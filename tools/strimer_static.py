#!/usr/bin/env python3
"""Set the Strimer Wireless to one static color through the SL V3 wireless TX dongle.

Built from L-Connect captures l06/l07 (docs/strimer-wireless.md). Sends the same
2-chunk message L-Connect sends for a static color, with a fresh message id,
repeated in ~155 ms cycles for a few seconds like L-Connect does.

Usage: .venv/bin/python tools/strimer_static.py 0000fe   # R G B hex, fe = full
"""
import sys
import time

import usb.core

VID, PID = 0x0416, 0x8040
EP_OUT = 0x01

PKT_HDR = bytes.fromhex("08 01".replace(" ", ""))
TX_ID = bytes.fromhex("12200217c2881970")          # constant in all captures
RX_ID = bytes.fromhex("e0cf1672ab3c")              # Strimer's binding controller ID
CHUNK0 = bytes.fromhex("00000013000108840000000000" + "8c")
STATIC_TMPL = "7e000000f7{rgb}ffffffa103afbaff307e"

# LED safety (same rule as the Lian Li hub): cap R+G+B at 460.
LED_SUM_LIMIT = 460


def limit(r, g, b):
    s = r + g + b
    if s > LED_SUM_LIMIT:
        k = LED_SUM_LIMIT / s
        r, g, b = int(r * k), int(g * k), int(b * k)
    return r, g, b


def packet(n, body=b""):
    p = bytes([0x10, n]) + PKT_HDR + body
    return p + bytes(64 - len(p))


def first_packet(msg_id, chunk, count, data):
    return packet(0, TX_ID + RX_ID + msg_id.to_bytes(4, "big") + bytes([chunk, count]) + data)


def main():
    rgb = sys.argv[1] if len(sys.argv) > 1 else "0000fe"
    r, g, b = limit(*bytes.fromhex(rgb))
    rgb = bytes([min(r, 0xFE), min(g, 0xFE), min(b, 0xFE)]).hex()

    # Captured ids were 0x0414c80e..0x041b646f and rose like a ms clock; use a larger one.
    msg_id = 0x05000000 + (int(time.time() * 1000) & 0x00FFFFFF)
    c0 = first_packet(msg_id, 0, 2, CHUNK0)
    c1 = first_packet(msg_id, 1, 2, bytes.fromhex(STATIC_TMPL.format(rgb=rgb)))
    blanks = [packet(1), packet(2), packet(3)]
    cycle = [c0, *blanks, c1, *blanks]

    print(f"color {rgb}  message id {msg_id:08x}")
    print("c0", c0.hex())
    print("c1", c1.hex())
    if "--dry" in sys.argv:
        return

    dev = usb.core.find(idVendor=VID, idProduct=PID)
    if dev is None:
        sys.exit("TX dongle 0416:8040 not found")
    if dev.is_kernel_driver_active(0):
        dev.detach_kernel_driver(0)
    try:
        dev.get_active_configuration()
    except usb.core.USBError:
        dev.set_configuration()

    for _ in range(20):                    # ~3 s, like L-Connect's steady resend
        for p in cycle:
            dev.write(EP_OUT, p, timeout=200)
            time.sleep(0.00015)
        time.sleep(0.155)
    usb.util.dispose_resources(dev)
    print("sent 20 cycles")


if __name__ == "__main__":
    import usb.util  # noqa: E402
    main()
