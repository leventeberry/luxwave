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

## Pairing discovery via the RX dongle (from capture `l08`, not replayed yet)
On service start L-Connect queries the **RX** dongle `0416:8041` (bulk OUT `0x01`, IN `0x81`, 64-byte packets):

- OUT `10 01 00 …` → IN `10 01 80 10 | 02 17 c2 88 19 70 | e0 cf 16 72 ab 3c | 08 01 00 58 cf fd 02 00 | 04 1b 64 6f | 00… | a3 a3 a3 a3 00 1c | e0 cf 16 72 ab 3c | … 08 ff …`
  followed by `ff 00 00 … 1c …`. Later replies use `10 01 0e 19`, `10 02 80 10`, `10 02 0e 19` with the same body.
- `02 17 c2 88 19 70` = the **Strimer's own ID**; `e0 cf 16 72 ab 3c` = the **bound controller ID**.
  Together they are exactly bytes 6–17 of every TX frame (bytes 4–5 are `12 20`).
- `04 1b 64 6f` = the **message id the Strimer last applied** (the last change in capture `l07`).

So the pairing IDs can be read from the RX dongle instead of being typed in by hand.
The TX also sent `10 00 08 ff 12 15 ff ff ff ff ff ff e0 cf 16 72 ab 3c ff` (all-`ff` device id, ~7 s, service stopping?)
and `10 00 08 ff 12 14 00 … e0 cf 16 72 ab 3c` (13.75 s), plus `11 08 00 00` (12.6 s); meaning unknown.

## All effects captured (capture `l13`, not decoded yet)
Capture `captures/filtered/l13-strimer-all-effects` has every **All**-mode effect (27) and Separate-mode static colors,
matched to names with window screenshots. List messages with `tools/strimer_messages.py captures/filtered/l13-strimer-all-effects.txt`.
Each effect is one message; the dongle/Strimer then plays it on its own. The body looks **compressed** (LZ-style:
flag bytes such as `f7` followed by literals, e.g. the static RGB); body bytes 0–3 look like a little-endian length.
The same effect gives a byte-identical body (#11 and #30 GradientRibbon), so bodies can be replayed as-is even before
the compression is understood.

| # | t (s) | Effect | Message id | Chunks | Body length | Header bytes 4–13 |
|---|---|---|---|---|---|---|
| 1 | 8 | Separate static | `0267921d` | 2 | 27 | `00 01 08 84 00 00 00 00 00 8c` |
| 2 | 13 | Separate static | `0267a5ea` | 2 | 27 | `00 01 08 84 00 00 00 00 00 8c` |
| 3 | 21 | Separate static | `0267c4e2` | 2 | 27 | `00 01 08 84 00 00 00 00 00 8c` |
| 4 | 28 | Separate static | `0267df73` | 2 | 27 | `00 01 08 84 00 00 00 00 00 8c` |
| 5 | 37 | Separate static | `02680495` | 2 | 27 | `00 01 08 84 00 00 00 00 00 8c` |
| 6 | 44 | Separate static | `02681ea9` | 2 | 33 | `00 01 08 84 00 00 00 00 00 8c` |
| 7 | 49 | Separate static | `02683312` | 2 | 33 | `00 01 08 84 00 00 00 00 00 8c` |
| 8 | 54 | Separate static | `02684716` | 2 | 37 | `00 01 08 84 00 00 00 00 00 8c` |
| 9 | 62 | Separate static | `0268641b` | 2 | 42 | `00 01 08 84 00 00 00 00 00 8c` |
| 10 | 71 | Separate static | `02688659` | 2 | 43 | `00 01 08 84 00 00 00 00 00 8c` |
| 11 | 76 | GradientRibbon | `02689e1f` | 11 | 2059 | `00 00 c0 84 00 00 00 00 00 2c` |
| 12 | 82 | Color Transfer | `0268b2bc` | 2 | 200 | `00 00 24 84 00 00 00 00 00 60` |
| 13 | 87 | Fade Out | `0268c78b` | 6 | 947 | `00 00 78 84 00 00 00 00 00 2c` |
| 14 | 94 | Contest | `0268e273` | 22 | 4410 | `00 01 8c 84 00 00 00 00 00 2c` |
| 15 | 101 | Cross Over | `0268fb45` | 5 | 856 | `00 00 2c 84 00 00 00 00 00 2c` |
| 16 | 107 | Bullet Stack | `02691492` | 15 | 2898 | `00 00 e2 84 00 00 00 00 00 2d` |
| 17 | 115 | Twinkle | `026932f1` | 28 | 5886 | `00 00 c8 84 00 00 00 00 00 2c` |
| 18 | 122 | Parallel | `02694fa7` | 15 | 2916 | `00 01 8c 84 00 00 00 00 00 2c` |
| 19 | 129 | Shock Wave | `0269699c` | 7 | 1283 | `00 00 84 84 00 00 00 00 00 2c` |
| 20 | 136 | Ripple | `02698739` | 12 | 2260 | `00 01 08 84 00 00 00 00 00 2c` |
| 21 | 141 | Voice | `02699994` | 3 | 360 | `00 00 13 84 00 00 00 00 00 2c` |
| 22 | 147 | Drizzling | `0269b212` | 10 | 1866 | `00 01 08 84 00 00 00 00 00 2c` |
| 23 | 153 | Endless | `0269c77e` | 7 | 1120 | `00 00 b0 84 00 00 00 00 00 2c` |
| 24 | 159 | ShuttleRun | `0269e00c` | 8 | 1488 | `00 00 78 84 00 00 00 00 00 2c` |
| 25 | 165 | River | `0269f80d` | 2 | 185 | `00 00 16 84 00 00 00 00 00 2c` |
| 26 | 173 | Hourglass | `026a1594` | 6 | 1096 | `00 00 ac 84 00 00 00 00 00 2c` |
| 27 | 180 | Pioneer | `026a3107` | 2 | 152 | `00 00 16 84 00 00 00 00 00 2c` |
| 28 | 185 | Electric Current | `026a474f` | 7 | 1310 | `00 00 88 84 00 00 00 00 00 2c` |
| 29 | 191 | Transformation | `026a5aa2` | 6 | 1077 | `00 00 58 84 00 00 00 00 00 2c` |
| 30 | 196 | GradientRibbon | `026a6f4e` | 11 | 2059 | `00 00 c0 84 00 00 00 00 00 2c` |
| 31 | 201 | RainbowWave | `026a84d8` | 7 | 1264 | `00 00 46 84 00 00 00 00 00 2c` |
| 32 | 207 | Snooker | `026a9d07` | 5 | 847 | `00 00 9c 84 00 00 00 00 00 2c` |
| 33 | 212 | Mixing | `026ab010` | 3 | 243 | `00 00 22 84 00 00 00 00 00 22` |
| 34 | 219 | Ping-Pong | `026ac9ce` | 3 | 227 | `00 00 90 84 00 00 00 00 00 30` |
| 35 | 227 | Runway | `026ae909` | 2 | 85 | `00 00 30 84 00 00 00 00 00 30` |
| 36 | 233 | Tide | `026b00c2` | 3 | 431 | `00 00 42 84 00 00 00 00 00 2c` |
| 37 | 240 | Blow Up | `026b1a92` | 6 | 1055 | `00 01 14 84 00 00 00 00 00 3e` |
| 38 | 245 | Meteor | `026b3116` | 4 | 521 | `00 00 b4 84 00 00 00 00 00 3c` |
| 39 | 251 | Meteor | `026b47fd` | 4 | 502 | `00 00 b4 84 00 00 00 00 00 3c` |
| 40 | 267 | Separate static | `026b8635` | 2 | 43 | `00 01 08 84 00 00 00 00 00 8c` |
| 41 | 272 | Separate static | `026b9860` | 2 | 19 | `00 01 08 84 00 00 00 00 00 8c` |

Separate mode (#1–10): the user set strips to different colors one by one; the body grows from 27 to 43 bytes.

## Speed, brightness, direction, colors (capture `l15`, Meteor in All mode)
Minimal pairs on one effect, matched with window screenshots:
- **Speed is header byte 13 only** (chunk 0, the byte after `00 00 00 00 00`); the body stays byte-identical.
  `69` = 0%, `5a` = 25%, `4b` = 50%, `3c` = 75%, `2d` = 100% (steps of 15; lower = faster, likely a frame delay).
  Static messages use `8c`.
- **Brightness scales the color bytes inside the body** (same as static): full `fd`, 75% `be`, 50% `7f`, 25% `3f`.
  At 0% L-Connect sends a short 15-byte body (`7f 00 00 00 fd 00 ff ff 7f f9 fa ab 30 7f 00`), i.e. off.
- **Direction** gives a different body (Meteor: 502 bytes one way, 521 the other; the 521-byte one is `l13` #38).
- **Color Set** (Meteor has a 6-color palette): each edit changes the body with the same overall structure;
  body bytes 0–1 also change (`c4 0f` → `8f 01`), so the first u32 is probably not a plain length.

So a stored effect body can be re-used with any speed (patch header byte 13) and brightness (scale its color
bytes) before the compression is decoded; colors and direction still need the decoder or a captured body.
The capture stopped at ~100 s (recording interrupted), after the color edits.

## TX dongle query `11 08` (capture `l16`)
L-Connect sends `11 08 00 …` to the **TX** dongle (EP `0x01`); it answers on IN `0x81` with
`11 e0 cf 16 72 ab 3c 00 5f 32 50 00 10 …`: the **controller ID** followed by a counter that rises steadily
(`5f3250` → `5f3aa0` → `5f42fc` …, roughly every 1.3 s), probably the dongle's clock. With the RX query (`10 01`)
this gives every ID needed for TX frames without manual entry.

## Effects from Linux (2026-12-14)
LuxWave replays the 26 effect messages from `l13` (`luxwave/drivers/strimer_effects.json`, generated by
`tools/strimer_extract_effects.py`, which checks that re-chunking reproduces every captured message byte for byte).
- Chunk 0 = header (14 bytes; Bullet Stack has 15), body chunks = 220 bytes each (40 in packet `10 00`,
  60 in each of `10 01`–`10 03`).
- Speed: header byte 13 scaled relative to the captured value (L-Connect default = speed 3 of 0–4); for Meteor
  this gives exactly L-Connect's `69`…`2d`.
- Confirmed on hardware: RainbowWave (7 chunks) and Twinkle (28 chunks, the largest).
- Still open: decoding the body compression (custom colors, direction, brightness).
