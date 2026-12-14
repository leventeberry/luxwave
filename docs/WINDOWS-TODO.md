# Windows to-do list

Work through this in Windows, then bring everything back to Linux.
Put screenshots in `screenshots/` and captures in `captures/` (or on a USB stick).

---

## Part 1 — Screenshots (do these first, ~5 min)

Open **L-Connect** and take these screenshots (Win+Shift+S, then save):

| # | Screenshot | File name | Why we need it |
|---|---|---|---|
| 1 | L-Connect **main screen** showing all devices | `01-lconnect-main.png` | Shows which controller the 7 fans are on (wireless vs SL-Infinity hub) |
| 2 | The **fan / lighting page** for the fans | `02-fan-lighting.png` | Shows how L-Connect groups the fans and which effects exist |
| 3 | The **fan speed page** (if there is one) | `03-fan-speed.png` | Shows fan speed options we might add later |
| 4 | Any **device / settings / about** page that shows firmware versions | `04-firmware.png` | Firmware versions help match the protocol |
| 5 | The **Galahad II LCD** page | `05-lcd.png` | Shows what the LCD can display |
| 6 | Windows **Device Manager** → View → Devices by connection, with the Lian Li USB devices expanded | `06-device-manager.png` | Shows which USB port each device is on |

If one of these pages doesn't exist, skip it and note that.

**After Part 1 you can stop** if you're short on time — the screenshots alone tell us which device to target.

---

## Part 2 — Install Wireshark

1. Download from https://www.wireshark.org/download.html (Windows x64 installer).
2. During install, **tick "Install USBPcap"** when asked. This is required.
3. Reboot Windows if the installer asks.

---

## Part 3 — Captures (~20 min)

### ⚠️ Privacy
USB capture records **everything** on the USB bus, including your keyboard.
**Don't type passwords or anything private while a capture is running.**
Captures are not committed to git (they're in `.gitignore`).

### How to do one capture
1. **Close L-Connect fully** (also from the system tray) — except where a step says otherwise.
2. Open **Wireshark** as Administrator.
3. Select **every `USBPcap` interface** in the list (Ctrl+click), then click the blue shark fin to start.
4. Do **only the one action** listed below, then wait ~3 seconds.
5. Click the red square to stop.
6. File → Save As → `.pcapng`, with the exact file name below.

**One change per capture.** That's what lets us see which bytes mean what.

### Capture list

| # | Action | File name |
|---|---|---|
| 0 | Start capture, **then open L-Connect**, wait until the fans light up | `00-lconnect-startup.pcapng` |

For the rest, leave L-Connect open; start a new capture before each change:

| # | Action (fans) | File name |
|---|---|---|
| 1 | Set all fans to **static / solid red** | `01-fans-static-red.pcapng` |
| 2 | Set all fans to **static green** | `02-fans-static-green.pcapng` |
| 3 | Set all fans to **static blue** | `03-fans-static-blue.pcapng` |
| 4 | Set **only the top group** to static white (others unchanged) | `04-top-only-white.pcapng` |
| 5 | Static red, then change **brightness** to the lowest step | `05-brightness-low.pcapng` |
| 6 | Change effect to **Rainbow** | `06-effect-rainbow.pcapng` |
| 7 | Change rainbow **speed** to fastest | `07-rainbow-speed-fast.pcapng` |
| 8 | Change **fan speed** (if possible) to a fixed low value | `08-fan-speed-low.pcapng` |

LCD (optional, only if there's time):

| # | Action (Galahad II LCD) | File name |
|---|---|---|
| 9 | Change the LCD to show **CPU temperature** (or any built-in display) | `09-lcd-temp.pcapng` |
| 10 | Change AIO pump/ring **lighting to static red** | `10-aio-static-red.pcapng` |

### Write down anything odd
If something didn't work, or a step lit up the wrong fans, write a line about it in
`captures/NOTES.txt` — e.g. "04: top white also turned rear fan white".

---

## Part 4 — Bring it back to Linux

Copy `screenshots/` and `captures/` to a USB stick (or a shared drive), boot into Linux,
put them in `~/Development/lianli-linux/`, and run `claude --continue` from your home folder.
