# Galahad II LCD AIO — protocol notes

USB ID `0416:7395`, product string `LianLi-GA_II-LCD_v1.4`.
Source: USB captures of L-Connect 3 v2.0.28 on Windows (`captures/filtered/l0*`, details in `captures/NOTES.md`).
Ring LED static color confirmed from Linux (2026-12-14), see below.

## Transport
All traffic uses the **bulk** endpoints: OUT `0x02`, IN `0x81`. No HID reports are used for these functions.

Every message, in both directions:

```
<type> <cmd> <length: u32 big-endian> <payload: length bytes>
```

- type `01` = command / reply
- type `02` = data (screen video), with a different header, see below

## Commands seen
| Message | When | Meaning |
|---|---|---|
| `01 81 00000000` | every 1 s | status request |
| reply `01 81 00000007 00 00 0d d4 01 20 02` | every 1 s | bytes 2–3 = **pump RPM** (`0x0dd4` = 3540); rest unknown |
| `01 8b 00000002 00 2f` | every 1 s | 16-bit value, `0x2f` = 47 → probably CPU temperature for the screen |
| `01 8a 00000002 01 39` | every 1 s | unknown (`0x0139` = 313, sometimes `0x0138`) |
| `01 83 00000013 <19 bytes>` | when the ring setting changes | **ring LED ("Screen LED")** |
| `01 86 00000000` → replies `01 86 00000032 "N9,01,HS,SQ,CA_II-Vision,V2.01.02E,1.4"`, `01 86 0000011b "Oct 22 2024,10:39:15"` | service start | **device / firmware info** (firmware V2.01.02E, built 2024-10-22) |
| `01 85 00000014 <20 bytes>` | app start | probably **Fan LED** settings: `03 04 00 ff 00 00 00 … 18` (static, 100%, red, `0x18`=24) |
| `02 0c` + video-style header, 8-byte payload `04 64 00 00 00 00 00 1e` | app start, brightness change | **screen settings**: payload byte 1 = **brightness %** (confirmed: `0x64` 100, `0x4b` 75, `0x32` 50); bytes 0 (`04`) and 7 (`1e` = 30, maybe fps) unknown. Device echoes it back on IN `0x81` |
| `02 0d …` | ~150 packets/s | **screen content as H.264 video**, see below |

## Screen video (`02 0d`)
Each video frame is split into chunks of up to 1013 bytes, one chunk per bulk packet:

```
02 0d <frame length: u32 BE> <chunk index: u24 BE> <chunk length: u16 BE> <chunk data>
```
Example: a 2560-byte frame = chunks 0, 1, 2 of `0x3f5`, `0x3f5`, `0x216` bytes.

Joining the chunks in order gives a plain Annex-B H.264 stream (start codes `00 00 00 01`).
Decoded from capture `l01` (raw file) — it showed the L-Connect dashboard (screenshot not included):
- **480×480**, Baseline profile (66), level 3.0
- ~24 frames/s (969 frames in 40 s)
- SPS + PPS + IDR keyframe once a second, P-frames in between
- frame sizes from 11 bytes to ~74 KB

So to show our own content, Linux has to encode 480×480 Baseline H.264 and send it in this chunk format.

## Ring LED (`01 83`, 19-byte payload)
```
idx: 0  1  2  3  4  5  6  7..18
     00 03 LV 00 RR GG BB 00...      (LV = brightness step)
```
| Byte | Seen | Meaning |
|---|---|---|
| 0 | `00` | unknown |
| 1 | `03` | effect (Static Color) — other effects not captured yet |
| 2 | `04` / `03` / `02` | brightness step: 100% / 75% / 50% |
| 3 | `00` | unknown |
| 4–6 | `ff 00 00` red, `00 00 ff` blue | color, R G B (G position assumed, not yet seen non-zero) |

Static red: `01 83 00 00 00 13 00 03 04 00 ff 00 00` + 12 zero bytes.
The ring changes immediately; L-Connect has no Apply step for it.

## Open questions
- Other ring effects (Rainbow, Breathing, …) and their speed/direction bytes.
- Whether the `01 86` info request is required before video. The video and polling come from the background service
  (`LConnectService`), not the app. On service start (capture `l08`) it sends only: `01 86` → `02 0c` + `01 85` + `01 83` → video.
  So the minimal sequence to try from Linux is: `02 0c` (screen settings), then `02 0d` frames.
- Whether a single keyframe stays on screen, or the stream must keep running; whether still images use a different command.
- Limits on bitrate / frame size the device accepts.
- What `01 8a` carries.

## Confirmed from Linux (2026-12-14)
- The "bulk" endpoints are really **HID interrupt** endpoints on interface 1. The HID report descriptor has
  report ID `01` (63 B + ID = 64 B) and report ID `02` (1023 B + ID = 1024 B).
  So the message "type" byte `01`/`02` is the HID report ID, and messages are written as plain hidraw reports.
- A test script (now `luxwave/drivers/ga2lcd.py`) sending `00ff00` wrote one 64-byte report to the AIO's hidraw node (`01 83 …`), and the ring turned
  from red to **green**. No init sequence and no `01 86` first. This confirms the green byte is at index 5.
- A brightness test (`02 0c`, now in `luxwave/drivers/ga2lcd_screen.py`): the device **accepts and echoes** it, but switching
  between 5% and 100% made no visible change while the screen showed its built-in Lian Li logo (no video stream).
  Likely theory: brightness only applies to streamed content. Retest once we send our own `02 0d` frames.

## Screen streaming confirmed from Linux (2026-12-14)
`luxwave/drivers/ga2lcd_screen.py`: ffmpeg/libx264 encodes Baseline 480×480 at 24 fps with one slice per frame and
a keyframe every second. Access units are split into `02 0d` chunks of up to 1013 bytes and written as
1024-byte HID reports to hidraw. One `02 0c` settings report goes first. **No `01 86` handshake was needed.**
A 20 s test pattern played smoothly (confirmed by user). The engine's `ScreenPlayer` loops the clip continuously.
