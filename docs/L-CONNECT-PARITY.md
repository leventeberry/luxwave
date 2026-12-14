# L-Connect parity (hardware feature status)

> Written by Claude on Windows during the capture sessions. The product roadmap is [../ROADMAP.md](../ROADMAP.md);
> this page tracks which L-Connect features are decoded and which LuxWave implements.

Goal: everything L-Connect 3 does for this hardware, in one cleaner app. All protocols below were captured from
L-Connect / MSI Center on Windows (`captures/NOTES.md`); write tests happen on native Linux.

## Where we stand (2026-12-14)
| Feature | Protocol | In LuxWave | Notes |
|---|---|---|---|
| SL-Infinity fan lighting | confirmed from Linux | static + hardware effects | `docs/sl-infinity.md` |
| MSI headers + dragon | confirmed from Linux | hardware effects | `docs/msi-mystic-light.md` |
| Galahad II pump ring | **all 12 effects decoded** | 11 hardware effects (Voice not yet) | `docs/ga2-lcd.md` → Ring LED |
| Strimer Wireless | static confirmed; 27 effects captured, body compressed | static + 26 effects (replayed, speed adjustable; colors/direction fixed) | `docs/strimer-wireless.md` |
| Strimer pairing IDs | readable from RX dongle (`10 01` query) | entered by hand | `docs/strimer-wireless.md` → Pairing discovery |
| LCD screen | 480×480 H.264 stream decoded | themes, pictures, GIFs, video | everything on the screen is rendered on the PC |
| LCD brightness | `02 0c` | — | had no visible effect on the idle logo; retest with video |
| Hub fan speed | `e0 10 62` sync, `e0 2P 00 DD` duty | — | `docs/sl-infinity.md` → Fan speed |
| Pump / AIO fan speed | `01 8a` / `01 8b` (sync flag + duty) | — | `docs/ga2-lcd.md` |

## Architecture change: a background service
Two features must keep running, not just apply once:
- the **LCD** needs a continuous video stream (L-Connect sends ~24 fps, keyframe every second);
- **fan/pump curves** must be re-evaluated from temperatures (L-Connect resends duty every second).

Plan: `luxwave-daemon`, a systemd **user** service that owns these devices; the GTK app becomes a front end
(talks to it over D-Bus or a Unix socket). One-shot lighting can keep going through the existing worker.

**Safety rules for the daemon**
- On exit, crash or suspend: hand fans and pump back to the motherboard (`e0 10 62 11/22/44/88`, pump flag `01`).
  Use `systemd` `ExecStopPost` as a second line of defence.
- Minimum floors: pump never below 50% duty, fans never 0% unless the user explicitly enables zero-RPM.
- Untested: what the hub/pump do if per-second updates just stop. Test this first, with the motherboard
  fallback ready, before shipping custom curves.

## Milestones
### 1. Pump ring effects (small)
- `drivers/ga2lcd.py`: map LuxWave effects onto ring codes `01`–`0c` (Rainbow, Rainbow Morph, Static, Breathing,
  Runway, Meteor, Ticker Tape, Fluctuation, Transmit, Colorful/Static Starry Night, Voice), plus speed, brightness,
  up to 4 colors, direction. One 64-byte report per change; no daemon needed.
- Add new names to `EFFECTS` where needed (morph, ticker tape, fluctuation, transmit, starry night).

### 2. Daemon + LCD screen (large, biggest visible win)
- Render 480×480 frames (Cairo/GTK snapshot or Pillow), encode H.264 **Baseline**, keyframe every ~1 s
  (GStreamer `x264enc`/`vaapih264enc`, or PyAV), send as `02 0d` chunks (`docs/ga2-lcd.md` → Screen video).
- First screen: a dashboard with CPU/GPU temperature and load, clock, pump/fan RPM — data from `lm-sensors`,
  `/proc/stat`, NVIDIA/AMD tools. Then: images, GIFs, video files, themes that follow the current lighting.
- Open questions to test: does a single keyframe stay on screen; bitrate limits; screen brightness with video.
- Dual boot: after Linux used the LCD, Windows L-Connect hangs until its service is force-restarted
  (`docs/ga2-lcd.md` → Dual boot). Consider sending the device back to an idle state on shutdown.

### 3. Fan and pump curves (medium, safety-critical)
- Curve editor in the UI (one graph per fan group + pump), presets matching L-Connect (Quiet, StdSP, HighSP, FullSP).
- Default stays **MB RPM Sync on**; taking over is an explicit choice.
- Show live RPM: hub `e0 04` read-back (u16 BE per port), pump RPM from the `01 81` reply.

### 4. Strimer effects (medium → research)
- Step 1: replay captured effect messages as stored blobs with a fresh message id (default colors/speed).
- Step 2: decode the body compression (LZ-style; compare `l13` messages, static bodies, Separate-mode growth)
  to get custom colors, speed and per-strip control.
- Auto-detect pairing IDs from the RX dongle and drop the manual entry.

### 5. Polish
- Fewer pages than L-Connect: one "look" applied everywhere, per-device overrides, live previews (already the
  LuxWave model); add the LCD as a designable screen and fans as one curve page.
- Start-at-login via the daemon; tray/status indicator.

## Still needs Windows captures (only if wanted)
- Ring and hub steps below 50% brightness/speed (probably `01` = 25%, `00` = 0%).
- Strimer Separate mode with *effects* per strip.
