# Prompt for Claude Code on Windows

Copy everything inside the box below into Claude Code on the Windows install.

````
You're helping me reverse engineer RGB/LCD USB protocols so I can control my PC's
lighting from Linux. I dual-boot; the Linux side is already set up. Your job on
Windows is ONLY to record USB traffic while the official apps change settings,
then commit the results to my repo. You never send anything to the devices.

## Repo
GitHub repo: leventeberry/luxwave.
Clone it (or pull if it exists) into %USERPROFILE%\Development\lianli-linux.
Read docs/STATUS.md and docs/msi-mystic-light.md first for context.

## Hardware (USB VID:PID)
- MSI Mystic Light motherboard controller 0db0:0076 (board MSI MPG X870E CARBON WIFI).
  Headers: JAF -> Lian Li SL-Infinity hub (top 3 + bottom 3 fans), JARGB 1 -> rear fan,
  JARGB 2 -> case edge strips, JARGB 3 unused. Plus onboard LEDs (MSI dragon logo).
- Lian Li SL-Infinity hub 0cf2:a102 (in "MB Lighting Sync" mode)
- Lian Li Galahad II LCD AIO 0416:7395 (LCD screen + pump ring LEDs)
- Lian Li SL V3 wireless TX 0416:8040 / RX 0416:8041 -> drives a Strimer Wireless cable

## Questions the captures must answer
1. MSI: which USB messages turn the onboard dragon LEDs on/off and set their color?
2. MSI: how does MSI Center control the JAF header (Lian Li hub fans)?
3. Galahad II LCD: how are the pump ring LEDs and the screen content set?
4. Strimer Wireless: how does L-Connect set its color/effect through the TX dongle?

## Setup (ask me before installing anything or running anything as admin)
1. Wireshark and USBPcap are ALREADY installed. Just verify: `tshark -D` should list
   USBPcap interfaces. Only if it doesn't, tell me before changing anything.
2. Make sure MSI Center (with the Mystic Light feature) and L-Connect 3 are installed.
   Do NOT accept or run any firmware updates in either app.
3. Find which USBPcap interface (USBPcap1, USBPcap2, ...) carries each device:
   use `"C:\Program Files\Wireshark\USBPcapCMD.exe"` / Wireshark's interface list
   (extcap shows attached devices per root hub). Write the mapping into
   captures/NOTES.md.

## How to record each capture
- Use tshark from the command line, e.g.
  `"C:\Program Files\Wireshark\tshark.exe" -i \\.\USBPcapN -w captures\raw\<name>.pcapng -a duration:15`
  (capture on every USBPcap interface that has one of the devices above).
- Start the capture, then tell me exactly what to click, wait for me to say "done".
  I'll do ONE change per capture. You can't see the lights, so ask me what changed
  and write my answer into captures/NOTES.md next to the file name.
- Keep each capture short (10-20 s). Remind me not to type passwords while recording:
  USB capture also records the keyboard.

## Capture list
MSI Center (close L-Connect first, so only MSI Center talks to the MSI chip):
 m00-msicenter-startup      start capture, then open MSI Center -> Mystic Light
 m01-onboard-off            turn the onboard/motherboard LEDs off (dragon)
 m02-onboard-on             turn them back on
 m03-onboard-static-blue    onboard LEDs static blue
 m04-onboard-static-red     onboard LEDs static red
 m05-jaf-static-red         JAF header static red (if MSI Center exposes JAF separately)
 m06-all-rainbow            whole-system rainbow / color cycle
 m07-jargb1-static-green    JARGB 1 static green
L-Connect 3 (close MSI Center first):
 l00-lconnect-startup       start capture, then open L-Connect
 l01-aio-ring-static-red    GA II LCD page -> Screen LED / Fan LED: static red
 l02-aio-ring-static-blue   same, static blue
 l03-lcd-image              GA II LCD -> set a simple built-in image/style
 l04-lcd-brightness-50      LCD brightness to 50%
 l05-strimer-static-red     Strimer Wireless -> all strips static red
 l06-strimer-static-blue    Strimer Wireless -> all strips static blue
 l07-strimer-rainbow        Strimer Wireless -> a rainbow effect

## Privacy filter before committing (required)
Raw captures stay out of git (captures/raw/ and *.pcapng are git-ignored; keep it that way).
For each raw file, write a filtered copy that only contains the target devices' traffic:
1. Find the device address(es) for our VID:PIDs from the GET DESCRIPTOR responses
   (`usb.idVendor == 0x0db0` etc. -> note `usb.device_address` / `usb.bus_id`).
2. Export only those: `tshark -r raw\x.pcapng -Y "usb.device_address == N && usb.bus_id == B" -w filtered\x.pcapng`
3. Also export a readable text summary of the payloads:
   `tshark -r filtered\x.pcapng -T fields -e frame.number -e usb.endpoint_address -e usb.transfer_type -e usbhid.setup.bRequest -e usb.data_fragment -e usbhid.data -e usb.capdata > filtered\x.txt`
   Check the .txt contains no keyboard/mouse traffic before committing.
Commit only captures/filtered/*.txt, captures/filtered/*.pcapng (rename to .usbcap so
.gitignore doesn't drop them, or add an explicit !captures/filtered/*.pcapng rule) and
captures/NOTES.md. Then push.

## Rules
- Never write/send data to any USB device yourself. Capture only.
- Never install firmware updates.
- Ask before admin actions, installs or reboots.
- Commit with clear messages; push to the master branch when done.
- At the end, write a short summary in captures/NOTES.md: what was captured, anything
  odd, and any capture that failed.
````
