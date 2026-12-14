# Strimer Wireless (via SL V3 wireless TX) — protocol notes

The Strimer Wireless 24-pin cable (`StrimerW_1`, 6 strips) is controlled through the wireless **TX** dongle
`0416:8040`. The RX dongle `0416:8041` saw no traffic in any capture.
Source: L-Connect 3 v2.0.28 captures `captures/filtered/l05`–`l07` (details in `captures/NOTES.md`).
Nothing here has been replayed from Linux yet.

## Transport
Bulk OUT endpoint `0x01`, 64-byte packets. Every packet starts with `10 <n> 08 01`, `n` = 0–3:
a **frame** is 4 packets (`10 00`, `10 01`, `10 02`, `10 03`), unused space zero-filled.

L-Connect sends continuously, not only on change: each frame is repeated many times 1–2 ms apart,
with a new burst about every 0.16 s. A radio link likely needs this redundancy.

## Frame layout (first packet, `10 00`)
| Bytes | Example | Meaning |
|---|---|---|
| 0–3 | `10 00 08 01` | packet header |
| 4–11 | `12 20 02 17 c2 88 19 70` | constant in all captures; maybe the TX dongle's own ID |
| 12–17 | `e0 cf 16 72 ab 3c` | target receiver ID (L-Connect's "Binding Controller ID" for `StrimerW_1`) |
| 18–21 | `04 15 06 18` | **message id**, u32 BE; new for every change; rises like a ms clock |
| 22 | `00`, `01`, … | chunk index |
| 23 | `02` | chunk count (Static: 2, RainbowWave: 7) |
| 24– | | chunk data (continues in packets `10 01`–`10 03`) |

Chunks of one message are sent round-robin.

## Chunk 0: header
Static color: `00 00 00 13 00 01 08 84 00 00 00 00 00 8c`
RainbowWave:  `00 00 05 17 00 00 46 84 00 00 00 00 00 2c`

Bytes 0–3 look like the data length (19 for static, 1303 for RainbowWave). The rest is unknown.

## Chunk 1: static color data (19 bytes)
```
7e 00 00 00 f7 RR GG BB ff ff ff a1 03 af ba ff 30 7e
```
- `RR GG BB` = the color, confirmed with red `fe 00 00`, green `00 fe 00`, purple `a9 00 fe`.
  Full scale is sent as `fe`, not `ff`.
- **Brightness is baked into the color:** at 75% green became `00 bf 00`, at 50% `00 7f 00`.
- The other bytes did not change between captures. `7e … 7e` at both ends looks like framing.

## Open questions
- ~~Whether the dongle accepts a single burst~~: yes, see below.
- Meaning of bytes 4–11 and the rest of the chunk 0 header.
- Per-strip colors (all six strips were set the same in these captures).
- How animated effects are encoded (RainbowWave sends ~1.3 KB that looks compressed).
- ~~Whether the message id must increase~~: a fresh time-based id works, see below.

## Confirmed from Linux (2026-12-14)
A test script (now `luxwave/drivers/strimer.py`) sending `0000fe` turned the Strimer from static red to **blue**, with no init or handshake.
It sends 20 cycles (about 3 s) of c0 + blanks, c1 + blanks through TX 0416:8040 EP 0x01, with a fresh message ID.
This answers two open questions:
- A short burst is enough. The color stays after the script exits.
- Any new message ID works. It does not need to continue from L-Connect's IDs.
