#!/usr/bin/env python3
"""List the Strimer Wireless messages in a filtered capture's text summary.

Usage: tools/strimer_messages.py captures/filtered/<name>.txt [tx_address]

Reassembles each message sent to the TX dongle (64-byte packets 10 0N 08 01, 4 per chunk) and prints
one line per message id: time, chunk count, length from the header chunk, the rest of the header,
and the start of the body. See docs/strimer-wireless.md for the layout.
"""
import sys, collections
txt = sys.argv[1]
addr = sys.argv[2] if len(sys.argv) > 2 else "7"
msgs = collections.OrderedDict()   # msg id -> {first_t, count, chunks{idx: bytes}}
cur = []
for line in open(txt):
    f = line.rstrip("\n").split("\t")
    if len(f) < 11 or f[2] != addr or f[3] != "0x01" or f[5] != "0x00":
        continue
    d = f[10] or f[9] or f[8]
    if not d.startswith("10"):
        continue
    p = bytes.fromhex(d)
    if p[1] == 0:
        cur = [(float(f[1]), p)]
    elif cur:
        cur.append((float(f[1]), p))
        if p[1] == 3 and len(cur) == 4:
            t, p0 = cur[0]
            if p0[2] != 0x08 or p0[3] != 0x01:
                cur = []; continue
            mid = p0[18:22].hex(); idx, cnt = p0[22], p0[23]
            data = p0[24:] + b"".join(x[4:] for _, x in cur[1:])
            m = msgs.setdefault(mid, {"t": t, "cnt": cnt, "chunks": {}, "dev": p0[4:18].hex()})
            m["chunks"].setdefault(idx, data)
            cur = []
for mid, m in msgs.items():
    ch = m["chunks"]; hdr = ch.get(0, b"")
    body = b"".join(ch[i] for i in sorted(ch) if i > 0)
    total = int.from_bytes(hdr[0:4], "big") if hdr else -1
    print(f"t={m['t']:7.2f} id={mid} chunks={len(ch)}/{m['cnt']} len={total} hdr={hdr[4:14].hex(' ')} body={body[:max(0,min(total,40))].hex(' ')}")
