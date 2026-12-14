# Windows to-do: fan & pump speed (L-Connect)

Goal: learn how L-Connect 3 sets **fan speed** on the SL-Infinity hub and **pump speed** on the Galahad II
LCD, and how it **reads RPM**, so LuxWave can offer fan/pump curves on Linux.
The lighting captures from the first session are done (`captures/filtered/`, `captures/NOTES.md`).

Three ways to do it:
1. **Easiest: one long capture, with Claude on Windows timestamping each action** when you say "go"
   (next section). A screen recording is optional.
2. One short capture per action, by hand (the table further down).
3. Let Claude Code on Windows run the captures while you click (paste the prompt at the bottom).

> **Privacy:** USB capture records everything on that USB controller, including keystrokes.
> Don't type passwords while a capture runs. Only the filtered copies get committed.

> **Never** run a firmware update, "save to device" or factory reset while capturing.

---

## Easiest: one long capture, timestamped by Claude

Record everything in one go. Each time you say **"go"**, Claude on Windows writes down the exact time and
what you're about to do (`tools/mark.sh`), so every action can be matched to its USB packets.

1. Claude starts the USB capture for 10 minutes: `tools/wsl_capture.sh fan-session 600`.
2. For each row of the table below: Claude tells you what to click, you say **"go"**, Claude runs
   `tools/mark.sh "<action>"`, then you click. **Wait ~5 seconds before the next one.**
3. When the list is done, Claude stops the capture and commits the filtered capture,
   `captures/fan-session-marks.txt` and NOTES.md.

**Optional screen recording:** use OBS → *Window Capture* on L-Connect only, 720p, 15 fps
(roughly 20–40 MB for 10 minutes). Avoid Xbox Game Bar's default — a few hundred MB. Don't commit the
video; upload it to Claude in the Linux chat.

## Before you start (2 min)
1. Boot Windows. Open **L-Connect 3** and note how the fan speed is set now (screenshot the fan page:
   `screenshots/f-fan-page-before.png`) so you can put it back afterwards.
2. Note in `captures/NOTES.md`: is the hub's fan speed currently on **"MB sync"** (motherboard PWM) or set
   by L-Connect?

## Captures — one action each, ~3 s, then stop

Same method as last time (Wireshark on the USBPcap interface with the Lian Li devices, or
`tools/wsl_capture.sh <name> 15` from WSL). Leave L-Connect open unless the step says otherwise.

| # | In L-Connect, do exactly this | File name |
|---|---|---|
| f00 | Close L-Connect fully (tray too). Start capture, **open L-Connect**, wait 10 s | `f00-lconnect-start` |
| f01 | Don't touch anything for **15 s** (we're watching it read fan/pump RPM) | `f01-idle-rpm` |
| f02 | Port 1 fans: fixed speed **30 %** | `f02-port1-30` |
| f03 | Port 1 fans: fixed speed **60 %** | `f03-port1-60` |
| f04 | Port 1 fans: fixed speed **100 %** | `f04-port1-100` |
| f05 | Port **2** fans: fixed speed **60 %** (shows how ports are addressed) | `f05-port2-60` |
| f06 | Switch fan control to **MB sync / motherboard PWM** | `f06-mb-sync-on` |
| f07 | Switch back to **L-Connect / manual** control | `f07-mb-sync-off` |
| f08 | Pump speed: **lowest** setting | `f08-pump-low` |
| f09 | Pump speed: **highest** setting | `f09-pump-high` |
| f10 | If L-Connect has **fan curves**: pick or save a curve (tells us if curves live in the hub) | `f10-fan-curve` |
| f11 | **Quit L-Connect** while fans are at 30 % — then write down in NOTES.md what the fans do afterwards (stay at 30 %? go to 100 %? follow the motherboard?) | `f11-lconnect-quit` |

Finish: put everything back the way it was (from your screenshot), then quit L-Connect.

## Questions these answer (for the Linux side)
- Which bytes set a port's speed, and is it a % or an RPM target?
- How is RPM read back (and how often)?
- What happens when the software stops talking to the hub — this decides LuxWave's safety fallback.
- Pump: separate command on the AIO (`0416:7395`), or through the hub?

## Bring it back
Commit only `captures/filtered/` + `captures/NOTES.md` (raw captures stay out of git), boot Linux and tell
Claude "fan captures are in".

---

## Prompt for Claude Code on Windows (optional)

```
Pull leventeberry/luxwave (or the existing clone). Read docs/WINDOWS-TODO.md and captures/NOTES.md.
Your job is ONLY to record USB traffic with tools/wsl_capture.sh while I click in L-Connect 3.
Default: ONE long capture (`tools/wsl_capture.sh fan-session 600`, run in the background). For each row of
the table in docs/WINDOWS-TODO.md, tell me exactly what to click and wait; when I say "go", immediately run
`tools/mark.sh "<row id>: <action>"`, then wait ~5 s before giving me the next row. (If I ask for it instead:
one capture per row, waiting for me to say "done" after each.) Never send anything to a device, never install anything or run
as admin without asking, never accept firmware updates. Re-check the device addresses for the hub
(0cf2:a102) and AIO (0416:7395) first. After the last capture, write a short summary per capture into
captures/NOTES.md (which device sent/received what), commit captures/filtered/, captures/fan-session-marks.txt and NOTES.md, and push.
```
