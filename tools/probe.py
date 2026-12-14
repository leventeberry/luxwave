#!/usr/bin/env python3
"""Read-only probe of the Lian Li SL-Infinity hub.

Sends nothing to the device. Only reads the 6-byte feature report and
listens briefly for any unsolicited input reports.
"""
import sys
import time

import hid

VID, PID = 0x0CF2, 0xA102
REPORT_ID = 0xE0


def hexdump(data):
    return " ".join(f"{b:02x}" for b in data)


def main():
    infos = hid.enumerate(VID, PID)
    if not infos:
        sys.exit("SL-Infinity hub not found.")
    for info in infos:
        print(f"{info['path'].decode()}  iface={info['interface_number']}  "
              f"usage_page=0x{info['usage_page']:04x}  {info['product_string']}")

    dev = hid.device()
    try:
        dev.open(VID, PID)
    except OSError as e:
        sys.exit(f"Cannot open device ({e}). Is the udev rule installed?")

    print("manufacturer:", dev.get_manufacturer_string())
    print("product:     ", dev.get_product_string())
    print("serial:      ", dev.get_serial_number_string())

    try:
        feat = dev.get_feature_report(REPORT_ID, 7)  # report ID + 6 bytes
        print("feature 0xE0:", hexdump(feat))
    except OSError as e:
        print("feature read failed:", e)

    dev.set_nonblocking(True)
    print("listening for input reports for 2s...")
    end = time.time() + 2
    while time.time() < end:
        data = dev.read(65)
        if data:
            print("input:", hexdump(data))
        time.sleep(0.01)
    dev.close()


if __name__ == "__main__":
    main()
