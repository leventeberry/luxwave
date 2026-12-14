# MSI Mystic Light — research notes (2026-12-13)

Board: **MSI MPG X870E CARBON WIFI (MS-7E49)**, BIOS 1.A20. Lighting chip: 761-byte HID controller (`0db0:0076`).
Source read: OpenRGB master `Controllers/MSIMotherboardController/MSIMotherboard761Controller/` (commit `8e12f5b`, 2026-12-12).

## What OpenRGB knows about this board
Board table entry: `zone_set1`, `numof_onboard_leds = 0`, `DIRECT_MODE_ZONE_BASED`.
- Zones: JAF, JARGB 1, JARGB 2, JARGB 3 only.
- **No onboard LED zone** (dragon logo etc.) for this board → in Direct mode the onboard LEDs get nothing and go dark.

## Why the software rainbow is choppy
Every Direct-mode update in OpenRGB sends:
1. a configuration feature report (`SendConfiguration`), then
2. one 761-byte feature report **per zone** (JAF, JARGB 1, 2, 3).

That's ~5 large USB control transfers per frame. The chip can't keep up with 30 fps, so frames are dropped → steps instead of a smooth fade. This is a hardware/protocol limit, not a bug in our app.
Small win: setting unused JARGB 3 to 0 LEDs may skip one report per frame.

## Hardware effects exist in OpenRGB master, not in 1.1
Installed `openrgb 1.1` (Arch extra) only offers **Direct** for this chip.
OpenRGB master adds hardware modes that run *on the chip itself*:
Static, Off, Breathing, Lightning, Fire, Color wave, Color ring, Meteor
(with speed, brightness, direction, up to 4 colors; Static/Off can be saved to the chip).

Why this matters:
- Effects run on the chip → perfectly smooth, no program needs to keep running.
- Leaving Direct mode should let the onboard LEDs return to their own effect (unconfirmed on this board).
- The newest commit (`8e12f5b`) says hardware modes were added/tested for MS-7E83 — **untested on our MS-7E49**.

Available on Arch via AUR: `openrgb-git`.

## Plan for "premium" control
- **Hardware effects** (smooth, persistent) for everyday looks.
- **Software effects** only for things the chip can't do (CPU-temp colors, music, custom), accepting a lower frame rate.
- Contribution idea: add onboard LED support for MS-7E49 to OpenRGB (needs to find the onboard LED count/zone).

## Result (2026-12-13): hardware effects work on MS-7E49
Installed `openrgb-git` 1.1.139.g8e12f5b (AUR, plus `hidapi-hotplug`).
OpenRGB now lists modes: Direct, Static, Off, Breathing, Lightning, Fire, Color wave, Color ring, Meteor.

```bash
openrgb --noautoconnect -d 2 -m "Color wave" -c FF0000,00FF00,0000FF,FF00FF -s 50 -b 100
```
→ smooth rainbow on all fans, rear fan and case strips (confirmed by user). No background process needed.
Only Static/Off are flagged savable to the chip; Color wave likely resets on full power-off → re-apply at login.

## Dragon (onboard LED) experiments — 2026-12-13 evening
Tools: `tools/msi_dump_settings.py` (the experiment scripts were folded into `luxwave/drivers/msi761.py`).

| # | State before | Sent | Rear fan + case (JARGB 1/2) | Hub fans (JAF) | Dragon |
|---|---|---|---|---|---|
| 0 | fresh power cycle | (nothing) | default effect | rainbow | **lit** (green) |
| 1 | dragon lit | our 0x50 block, Color wave, onboard rows on | — | unchanged | stayed lit |
| 2 | dragon lit | same, Static: headers red, onboard `00 00 FF` | **red** ✅ | unchanged (ignores block) | stayed lit, green |
| 3 | dragon lit | `0x01 0x84` Gen2-off ports 0–3, then block #2 | red | unchanged | stayed lit |
| 4 | dragon lit | **OpenRGB-git CLI**: Color wave | rainbow | rainbow | **went dark** ❌ |
| 5 | dragon dark | block #2 with onboard `00 FF 00` | red | unchanged | **stays dark** |

Findings:
- Report 0x51 readback is identical with dragon on/off and shows mode 0x09 → **not the live state**; useless for this.
- Global switch (`0x01 0xBA`) was already ON (byte6 = 1) → OpenRGB's switch step is a no-op here.
- Our 0x50 settings block controls JARGB 1/2, **not JAF** (Lian Li hub chain) and **not the dragon**.
- Something in OpenRGB's sequence turns the dragon off, and our block can't turn it back on → off state latches until power-off.
- Not yet tested: OpenRGB's exact init block (onboard rows `09 00… 94 1e`) on its own; Direct-mode per-LED packets.
- Better source of truth: capture **MSI Center** in Windows (USBPcap) while toggling the onboard LEDs.

## SOLVED (2026-12-14): row 17 = onboard LEDs (dragon)
From MSI Center captures (`captures/NOTES.md` m01–m07) and a replay from Linux:
- On MS-7E49, rows 11–16 ("Onboard1–6" in OpenRGB) are **all zeros even in MSI Center** — unused.
- **Row 17** (OpenRGB's "Select all?") drives the **onboard LEDs / dragon**, and with flag `b5` acts as a
  sync-all row for the dragon + JARGB headers.
  - dragon off (m01): row 17 mode `00`
  - dragon on, MSI default rainbow (m02): row 17 `01 ff 00 00 00 ff 00 00 00 ff ff ff ff 03 14 1e`
- `tools/msi_replay.py captures/filtered/m02-onboard-on.pcapng 0` (save flag forced to 0) turned the dragon
  back on from Linux, from the dark state → **confirmed by user: dragon rainbow**.
- OpenRGB's init block writes row 17 as `09 …` (Direct dummy) and never sends onboard colors → dragon dark.
  **Upstream fix candidate:** for 761 boards with onboard LEDs, expose row 17 as an "Onboard" zone (hardware modes)
  instead of hardcoding it to Direct.
- Flag byte 15: bit `0x80` = off/inactive (`94`), `14` = default on, `b5` = Steady/sync active, `35` = seen on JAF.
- Modes in row byte 1: `00` Off, `01` Default (rainbow), `02` Steady (Static); OpenRGB's map adds `03` Fire,
  `04` Breathing, `05` Color ring, `06` Lightning, `08` Meteor, `09` Direct.

## Own driver (2026-12-14): `lianli/msi.py`
- Init like OpenRGB (`01 BA`/`01 BB` global switch, `01 84` port 0–3 off), then one 0x50 block:
  JARGB 1/2 rows with sync bit (`… 03 94 1e`), row 17 = chosen mode with sync bit `0x80` in opt2.
- **Confirmed:** static purple → dragon, rear fan (JARGB 1), case strips (JARGB 2) all purple. Dragon stays on.
- JAF Direct packet (`51 09 08 00 00 00 <count>` + RGB) had **no effect** because the hub is no longer in
  motherboard sync (L-Connect changed it); the hub is now driven directly, see `docs/sl-infinity.md`.
