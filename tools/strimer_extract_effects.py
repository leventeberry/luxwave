#!/usr/bin/env python3
"""Extract the Strimer Wireless effect messages from capture l13 into luxwave/drivers/strimer_effects.json.

Each message = a header chunk (length u32 BE, flags, speed at byte 13, …) + a body split into 220-byte chunks.
The script checks that re-chunking the body reproduces every captured chunk byte for byte.
Usage: tools/strimer_extract_effects.py   (run from the repo root)
"""
import base64
import collections
import json

TXT, TX_ADDR = "captures/filtered/l13-strimer-all-effects.txt", "7"
# Order of the messages in l13 (names from the window screenshots, docs/strimer-wireless.md)
NAMES = ["-"] * 10 + ["GradientRibbon", "Color Transfer", "Fade Out", "Contest", "Cross Over", "Bullet Stack",
                      "Twinkle", "Parallel", "Shock Wave", "Ripple", "-", "Drizzling", "Endless", "ShuttleRun",
                      "River", "Hourglass", "Pioneer", "Electric Current", "Transformation", "-", "RainbowWave",
                      "Snooker", "Mixing", "Ping-Pong", "Runway", "Tide", "Blow Up", "Meteor", "-", "-", "-"]

msgs, cur = collections.OrderedDict(), []
for line in open(TXT):
    f = line.rstrip("\n").split("\t")
    if len(f) < 11 or f[2] != TX_ADDR or f[3] != "0x01" or f[5] != "0x00":
        continue
    d = f[10] or f[9] or f[8]
    if not d.startswith("10"):
        continue
    p = bytes.fromhex(d)
    if p[1] == 0:
        cur = [p]
    elif cur:
        cur.append(p)
        if p[1] == 3 and len(cur) == 4:
            p0 = cur[0]
            if p0[2:4] == b"\x08\x01":
                m = msgs.setdefault(p0[18:22].hex(), {"cnt": p0[23], "chunks": {}})
                m["chunks"].setdefault(p0[22], p0[24:] + b"".join(x[4:] for x in cur[1:]))
            cur = []

assert len(NAMES) == len(msgs), (len(NAMES), len(msgs))
out = {}
for name, m in zip(NAMES, msgs.values()):
    ch = m["chunks"]
    assert len(ch) == m["cnt"]
    head = ch[0]
    body = b"".join(ch[i] for i in range(1, m["cnt"]))[:int.from_bytes(head[:4], "big")]
    assert [ch[i] for i in range(1, m["cnt"])] == [body[i:i + 220].ljust(220, b"\0") for i in range(0, len(body), 220)]
    if name != "-":
        hdr = head.rstrip(b"\0").ljust(14, b"\0")
        out[name] = {"header": hdr.hex(), "body": base64.b64encode(body).decode()}
json.dump(out, open("luxwave/drivers/strimer_effects.json", "w"), indent=1)
print(f"{len(out)} effects written; re-chunking matched all {len(msgs)} captured messages")
