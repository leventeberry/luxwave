# Capturing USB traffic for a new device

LuxWave learns how to talk to a new device by watching what its official Windows app sends over USB.
You record a few short captures on Windows; we decode them and build a test driver for you to try.
It takes about 15 minutes.

> **Privacy:** USB capture records *everything* on the same USB controller — including keystrokes from your
> keyboard. **Don't type passwords while capturing**, and follow step 5 so you only share your lighting device.

## 1. Install
- [Wireshark](https://www.wireshark.org/download.html) for Windows. During install, **tick "Install USBPcap"**,
  then reboot.
- Your device's official app (L-Connect, iCUE, Armoury Crate, MSI Center, …).

## 2. Find your device
In Wireshark, start a capture on each **USBPcap** interface in turn and change a color in the vendor app.
The interface whose packet counter jumps is the one your device is on. Note the device's **address**
(the number in the `Source`/`Destination` column, like `1.7.0`).

## 3. Record one capture per action
Start the capture, do **one** thing, wait 3 seconds, stop. Save each one (`File → Save As`, `.pcapng`) with a
name that says what you did:

| File | Do this in the vendor app |
|---|---|
| `00-app-start.pcapng` | Start the vendor app (capture running first) |
| `01-static-red.pcapng` | Set a static color: red |
| `02-static-blue.pcapng` | Change it to blue |
| `03-brightness-50.pcapng` | Set brightness to 50 % |
| `04-effect-<name>.pcapng` | Pick one effect (rainbow, breathing, …) — one file per effect |
| `05-off.pcapng` | Turn the lights off |

If your device has a screen: also record setting a picture, and changing the screen's brightness.

## 4. Never do these while capturing
Firmware updates, "save to device", factory reset. We only want lighting commands.

## 5. Keep only your device
For each file: in the filter bar type `usb.addr contains "1.7."` (your address from step 2), press Enter,
then `File → Export Specified Packets → Displayed only`. Share the exported files.

## 6. Share
Zip the files and attach them to your **device support request** on GitHub. We'll reply with a test version
to try — you're the tester, since we don't have your hardware.
