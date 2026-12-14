#!/usr/bin/env python3
"""Run OpenRGB's two MSI 761 startup steps one at a time, to see which one
turns the onboard (dragon) LEDs off and which one makes JAF obey.

  query      read the global switch state (0x01 0xBA) — read-only
  gen2off    disable Gen2 on ports 0-3 (0x01 0x84 ... port ... 0x00)
  switchon   set the global switch on (0x01 0xBB ... 0x01)

Run while OpenRGB is NOT running.
"""
import sys

import hid

VID, PID = 0x0DB0, 0x0076


def xfer(dev, payload):
    buf = bytearray(64)
    buf[:len(payload)] = payload
    dev.write(bytes(buf))
    reply = dev.read(64, 200)
    return bytes(reply)


def show(name, reply):
    print(f"{name:<12} reply: {reply[:16].hex(' ') if reply else '(none)'}")


def main():
    step = sys.argv[1] if len(sys.argv) > 1 else "query"
    dev = hid.device()
    dev.open(VID, PID)
    try:
        if step == "query":
            r = xfer(dev, [0x01, 0xBA])
            show("global sw", r)
            if r:
                print("byte1 == 0x5A means valid reply; byte6 =", r[6] if len(r) > 6 else None,
                      "(OpenRGB turns the switch on when this is 0)")
        elif step == "gen2off":
            for port in range(4):
                r = xfer(dev, [0x01, 0x84, 0, 0, 0, 0, port, 0x00])
                show(f"port {port}", r)
        elif step == "switchon":
            r = xfer(dev, [0x01, 0xBB, 0, 0, 0, 0, 0x01])
            show("switch on", r)
        else:
            sys.exit(__doc__)
    finally:
        dev.close()


if __name__ == "__main__":
    main()
