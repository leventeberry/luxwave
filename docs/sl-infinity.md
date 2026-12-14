# SL-Infinity hub — protocol notes

USB ID `0cf2:a102` (ENE), product string `LianLi-SL-infinity-v1.4`.

## HID report descriptor (from sysfs)

```
06 72 ff   Usage Page (Vendor 0xFF72)
09 a1      Usage (0xA1)
a1 01      Collection (Application)
85 e0        Report ID (0xE0)
09 10        Usage (0x10)  Input:   64 bytes
09 11        Usage (0x11)  Output: 352 bytes (0x160)
09 04        Usage (0x04)  Feature:  6 bytes
c0         End Collection
```

All traffic uses report ID `0xE0`:

| Direction | Size | Likely purpose (unconfirmed) |
|---|---|---|
| Input  | 64 B  | status / fan RPM replies |
| Output | 352 B | commands and LED color data |
| Feature| 6 B   | firmware version / device info |

## Observed (read-only probe, 2026-12-13)

- HID interface is interface 1 (`/dev/hidraw2`); interface 0 is the vendor-specific one.
- Manufacturer `ENE`, serial `6243168001`.
- Feature report `0xE0` reads `e0 50 00 00 00 00 00` → first data byte `0x50`, rest zero. Meaning unknown (firmware version? mode/state?).
- No unsolicited input reports in 2 s idle → the hub likely only replies after a command.

There is also a vendor-specific (class 255) interface alongside the HID one; purpose unknown.

## Candidate commands (from OpenRGB — UNCONFIRMED)

Source: OpenRGB `Controllers/LianLiController/LianLiUniHubSLInfinityController/`
(commit `8e12f5b`, 2026-12-12, GPL-2.0-or-later). Read for protocol facts only;
our code is written from these notes, not copied.

### Channel layout
- 8 channels total = 4 hub ports × 2 (inner fan LEDs + outer edge ring).
- Channel `c` (0–7) belongs to port `1 + c/2`.
- Up to 6 fans × 16 LEDs per channel (OpenRGB's max; real SL-INF fans may use fewer).

### Setting lights = 3 writes, ~5 ms apart

1. **Start** (65 bytes, zero-padded)
   `E0 10 60 <port 1-4> <fan count>` — OpenRGB hardcodes fan count = 4 (TODO in their code).
2. **Color data** (353 bytes, zero-padded)
   `E0 <30+channel> <R B G> <R B G> ...` — colors in **R, B, G order**, 3 bytes per LED.
3. **Commit** (65 bytes, zero-padded)
   `E0 <10+channel> <mode> <speed> <direction> <brightness>`

### Values
| Field | Values |
|---|---|
| mode | `01` static, `02` breathing, `04` spectrum cycle, `05` rainbow wave, `18` staggered, `1A` tide, `1C` runway, `1E` mixing, `20` stack, `21` stack multi, `22` neon, `23` color cycle, `24` meteor, `26` voice, `27` groove, `28` render, `29` tunnel; merged: `2A` meteor, `2B` runway, `2C` tide, `2D` mixing, `2E` stack multi |
| speed | `02` slowest, `01`, `00` medium, `FF`, `FE` fastest |
| direction | `00` left→right, `01` right→left |
| brightness | `00` 100%, `01` 75%, `02` 50%, `03` 25%, `08` off |

### Safety
OpenRGB scales any color whose R+G+B > 460 down to a sum of 460, "as per manufacturer limits",
to protect the LEDs. **Our code must do the same** (pure white 255,255,255 is 765 → scaled).

### Open questions for the Windows captures
- Real fan count byte in the Start packet (we have how many fans per port?).
- LEDs per fan for inner vs outer channel on real SL-INF fans.
- What the feature report byte `0x50` means.
- Fan speed (PWM/RPM) commands — the struct has addresses for them but no code uses them.

## Seen in L-Connect captures (2026-12-14, not replayed yet)

Capture `captures/filtered/l08-service-restart` (L-Connect service restart, `captures/NOTES.md`).
During normal running the service only reads: feature report `e0 50 …` once a second, and an RPM
read that returns `e0 04 dd 04 dd` = Port1/Port2 RPM as u16 BE (`0x04dd` = 1245).

On service start it **writes the hub's lighting**, matching the OpenRGB-derived commands above.
Order (first restart, ~30 ms apart; all colors red, sent as `ff 00 00` per LED):

1. `e0 10 60 0P 03` for P = 1..4: Start, **3 fans** per port
2. for channel 7 down to 0: `e0 3C <353-byte color data>` then `e0 1C 01 00 00 00` (commit: mode `01` static, speed `00`, direction `00`, brightness `00` = 100%)
3. `e0 60 00 01` — new, meaning unknown
4. `e0 10 63 00 01 02 03` — new, maybe port order/merge
5. `e0 10 62 11`, `e0 10 62 22`, `e0 10 62 44`, `e0 10 62 88` — new; per-port bitmask (port 1–4), maybe MB-sync or per-port enable
6. `e0 10 63 00 01 02 03` again
7. `e0 10 60 0P 04` for P = 1..4: Start again with **4 fans** per port (matches L-Connect's 4-fan setting)
8. step 2 again, `e0 60 00 01`, step 2 a third time, `e0 60 00 01`

The user saw the top and bottom fans flash red/green/blue, then turn solid red.
So the hub **does** take USB color commands; why OpenRGB's writes lit nothing on Linux is still open
(maybe the `e0 10 62` / `e0 60` steps, or MB Lighting Sync state at the time).

## Fan speed (capture `l14`; confirmed from Linux 2026-12-14)
- `e0 10 62 XY` per port: X = port bit (`1`,`2`,`4`,`8` for ports 1–4), Y = the same bit when MB RPM Sync is on, `0` when off.
  L-Connect sends `11 22 44 88` (sync on) or `10 20 40 80` (sync off). Also part of the startup sequence above.
- `e0 2P 00 DD`: **fan duty for port P+1** (`20`–`23` = ports 1–4), DD = duty in % (`0x28` = 40% gave ~840 RPM,
  `0x50` = 80% ~1680 RPM; max 2100 RPM for 120 mm SL-INF). While sync is off, L-Connect resends all four every
  second (its fan curves are computed on the PC from CPU temperature).
- RPM read-back: SET feature `e0 50 00`, then GET **input** report 0xE0 (64 B): bytes 1–2, 3–4, 5–6, 7–8 = ports 1–4 RPM, u16 BE.
- **The hub keeps the last duty forever** when nothing is sent (tested: 40 % held for 30 s of silence). There is no
  watchdog, so the software must hand ports back to the motherboard (`e0 10 62 11/22/44/88`) when it stops.

## Confirmed commands

- **Static color from Linux (2026-12-14):** `lianli/slinf.py` replays L-Connect's start sequence (`e0 50 01`, `e0 10 60 P N`, per channel `e0 3C` colors + `e0 1C` commit, `e0 60 00 01`) with purple → top and bottom fans purple. Confirmed by user.
- Transport detail: commands are 7-byte **feature** reports (`SET_REPORT` type 3); color data is a 353-byte **output** report (type 2).
- Layout seen in the capture: channel 2p = inner ring, 8 LEDs per fan; channel 2p+1 = outer ring, 12 LEDs per fan. Color order R, B, G.
- Why JAF stopped working: L-Connect takes the hub out of motherboard sync and the hub keeps its own setting, so the JAF signal is ignored. Driving the hub directly is the reliable route.
