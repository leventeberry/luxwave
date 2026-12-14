# Project status — 2026-12-14

## Goal
Control the case lighting on Linux from our own app, and add Linux support for the Lian Li
devices nobody supports yet.

## How the lighting is actually wired (confirmed)
From L-Connect screenshots (not included in this repo) and a live OpenRGB test with a photo:

| What lights up | Driven by | OpenRGB zone | Test color |
|---|---|---|---|
| Top 3 + bottom 3 SL-Infinity fans | MSI motherboard **JAF** header → SL-Infinity hub (MB Lighting Sync ON) | MSI Mystic Light, zone 0 `JAF` | red ✅ |
| AIO pump ring (Galahad II) | follows the same signal | (via JAF) | red ✅ |
| Rear fan | MSI **JARGB 1** | zone 1 `JARGB 1` | green ✅ |
| Case top/bottom edge strips | MSI **JARGB 2** | zone 2 `JARGB 2` | blue ✅ |
| Nothing found | MSI **JARGB 3** | zone 3 `JARGB 3` | yellow — unused |
| RAM (2× G.Skill) | ENE DRAM over SMBus | OpenRGB devices 0, 1 | untouched (own rainbow) |
| Strimer Wireless (24-pin cable) | SL V3 wireless TX/RX | not in OpenRGB | showed red during test (followed fans?) |
| AIO LCD screen | Galahad II LCD `0416:7395` | not in OpenRGB | shows Lian Li logo |

Key facts:
- **The SL-Infinity hub is in "MB Lighting Sync" mode** and follows the motherboard's JAF signal on Linux,
  where OpenRGB's direct hub commands lit nothing. But on Windows the L-Connect service **does** set the hub
  fans over USB on startup (capture `l08`, sequence in `docs/sl-infinity.md`), and MSI Center's JAF color
  had no effect there. Which source wins, and why the OpenRGB writes failed, is still open.
- **"MB RPM Sync" is ON** → the motherboard controls fan speed (ports 1–2 ≈ 1260 RPM; ports 3–4 empty, 0 RPM).
- The SL V3 wireless TX/RX is for the **Strimer Wireless** (`StrimerW_1`, 6 strips), **not** for fans.
  L-Connect's L-Wireless Fan Utility shows no wireless fans.
- L-Connect version: v2.0.28. L-Connect sees the hub as 4 ports × 4 fans (default config).

## What works on Linux today (no reverse engineering needed)
OpenRGB 1.1, MSI Mystic Light device, Direct mode:
```bash
openrgb --noautoconnect \
  -d 2 -z 0 -m direct -c FF0000 \              # fans + AIO ring (JAF)
  -d 2 -z 1 -sz 30 -m direct -c 00FF00 \       # rear fan
  -d 2 -z 2 -sz 30 -m direct -c 0000FF         # case strips
```
LED counts (30) on JARGB 1/2 are guesses; real counts still to be tuned.

## Reverse engineering targets — captured 2026-12-13/14, not yet replayed from Linux
USB captures of L-Connect and MSI Center were recorded from WSL on the Windows install
(`tools/wsl_capture.sh`, log in `captures/NOTES.md`, filtered captures in `captures/filtered/`).

1. **Galahad II LCD** (`0416:7395`) — `docs/ga2-lcd.md`. All bulk, no HID.
   - Ring LED: one 19-byte `01 83` command (brightness step + RGB).
   - Screen brightness: `02 0c` (payload byte 1 = %).
   - Screen content: **480×480 H.264 Baseline video**, streamed by the L-Connect background service
     in `02 0d` chunks (decoded from a capture).
   - Startup: `01 86` (firmware info) → settings → video. No other handshake seen.
2. **Strimer Wireless** via the TX dongle `0416:8040` — `docs/strimer-wireless.md`.
   Static color decoded (plain RGB, brightness baked in); message framing understood; effects not decoded.
3. **SL-Infinity hub** — full L-Connect startup sequence captured (`docs/sl-infinity.md`).
4. **MSI Mystic Light** — `0x50` block row meanings, sync-all row, effect codes, scan command (`captures/NOTES.md` m00–m07).

## Next steps
1. On native Linux: first write tests, one at a time — LCD ring color (`01 83`), then LCD brightness,
   then a single H.264 test frame / short stream.
2. Replay the hub startup sequence (`docs/sl-infinity.md`) to find out whether Linux can set the hub fans directly.
3. Strimer: send one static-color message through the TX dongle.
4. Tune LED counts for JAF / JARGB 1 / JARGB 2; keep building the GTK4 app on OpenRGB's SDK server.

## Decisions
- App stack: Python + GTK4 (libadwaita available).
- Use OpenRGB for everything it supports; only reverse engineer the gaps (LCD, Strimer Wireless).
- Never send firmware-update commands. Never run our scripts while the OpenRGB GUI is controlling the same device.
- LED safety: scale any color with R+G+B > 460 down to 460 on Lian Li hardware (from OpenRGB).
