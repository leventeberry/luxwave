<p align="center">
  <img src="docs/images/banner.png" alt="LuxWave — RGB lighting &amp; AIO screens for Linux" width="100%">
</p>

<p align="center">
  <a href="https://github.com/leventeberry/luxwave/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/leventeberry/luxwave/actions/workflows/ci.yml/badge.svg"></a>
  <a href="LICENSE"><img alt="License: GPL-3.0" src="https://img.shields.io/badge/license-GPL--3.0-8c3cff"></a>
  <img alt="Python 3.11+" src="https://img.shields.io/badge/python-3.11%2B-3776ab?logo=python&amp;logoColor=white">
  <img alt="GTK 4 + libadwaita" src="https://img.shields.io/badge/GTK%204-libadwaita-4a86cf?logo=gnome&amp;logoColor=white">
  <img alt="Linux" src="https://img.shields.io/badge/platform-Linux-fcc624?logo=linux&amp;logoColor=black">
  <img alt="Status: beta" src="https://img.shields.io/badge/status-beta-ff2d75">
  <a href="https://github.com/leventeberry/luxwave/discussions"><img alt="Discussions" src="https://img.shields.io/github/discussions/leventeberry/luxwave?color=00d4ff"></a>
</p>

<p align="center">
  <b>One good-looking app for your fans, motherboard, AIO, cables, RAM, keyboard and mouse.</b><br>
  Built for people who moved their gaming PC to Linux and found their lights stuck on one color.
</p>

<p align="center">
  One app instead of each brand's Windows-only software: <b>RGB lighting</b>, <b>fan &amp; pump curves</b> and
  <b>AIO LCD screens</b>. Native drivers for hardware other Linux tools don't support yet, plus every device
  OpenRGB supports.
</p>

<p align="center">
  <img src="docs/images/app-console.jpg" alt="The LuxWave Console: your PC connected to every device" width="100%">
</p>

## Contents

- [Biggest wins](#biggest-wins)
- [Features](#features)
- [Screenshots](#screenshots)
- [Fans & pump](#fans--pump)
- [AIO screen themes](#aio-screen-themes)
- [Supported hardware](#supported-hardware)
- [Supported distros](#supported-distros)
- [Install](#install)
- [Using LuxWave](#using-luxwave)
- [Your device isn't supported?](#your-device-isnt-supported)
  - [How device support works](#how-device-support-works)
- [Getting help](#getting-help)
- [Roadmap](#roadmap)
- [Contributing](#contributing)
- [Support the project](#support-the-project)
- [License](#license)

## Biggest wins

Things LuxWave does on Linux that, as far as we know, no other Linux tool does yet:

| | What you get | Why it matters |
|---|---|---|
| 🖥️ **AIO LCD screen** | Live temperature themes, your own pictures, GIFs and video on the Lian Li Galahad II LCD's 480×480 screen — plus a theme studio to design your own | On Linux the screen otherwise just shows the logo |
| 💧 **AIO pump control** | Pump speed curves, live pump RPM and **coolant temperature** for the Galahad II LCD | Your cooler is no longer stuck at whatever speed Windows left it on |
| 🌈 **Wireless cable lighting** | 26 animated effects for the Lian Li Strimer Wireless | Other Linux tools only support the wired Strimer |
| 🌀 **Fan curves that are safe** | Drag-to-shape temperature curves with live RPM — following CPU, GPU or coolant temperature — with speed floors, full speed above 90 °C and automatic hand-back to the motherboard | Other tools set a fixed speed; fan hubs keep their last speed forever, so safety matters |
| ✨ **All in one app** | Lighting, fans, pump and screen for every device — native drivers plus 1,200+ OpenRGB devices, one look synced everywhere | One app instead of several tools and each brand's Windows-only software |

Every native driver was built from USB captures of the vendor's software and tested on real hardware.
Own something similar that isn't supported yet? See [how device support works](#how-device-support-works).

## Features

- **Auto-detects your hardware** — no config files, no wiring diagrams.
- **A console for your whole PC** — your PC in the middle, every device connected to it, live temperatures,
  pump and fan speeds in the status bar.
- **Native drivers** for hardware nothing else on Linux supports (reverse engineered from USB captures).
- **Everything OpenRGB supports** (1,200+ devices) through a built-in bridge.
- **One look everywhere**, or give any device its own look — every effect shown as a live preview, plus a live
  animated drawing of each device in its current colors.
- **Fan & pump control** with a drag-to-shape curve editor — safe by default.
- **AIO screen themes** with a full design studio.
- **Effects run on the hardware** — smooth, with almost no CPU use.
- **Starts with your PC** (Menu → Start LuxWave at login); a small background engine keeps everything running
  after you close the window.
- **Unsupported device?** One click builds a privacy-safe support request.

## Screenshots

<p align="center">
  <img src="docs/images/demo.webp" alt="LuxWave running on real hardware: fans, Strimer cables, RAM, motherboard and the AIO screen" width="360"><br>
  <sub>Real hardware — fans, Strimer cables, RAM, motherboard and the AIO screen, all driven by LuxWave</sub>
</p>

| | |
|---|---|
| <img src="docs/images/app-fan-hub.jpg" alt="Device page: live fans, effects and the color ring"> | <img src="docs/images/app-strimer.jpg" alt="Strimer page with 26 effects"> |
| **Device pages** — a live drawing of each device, every effect, the hue-ring color picker | **Strimer Wireless** — 26 animated effects |
| <img src="docs/images/app-fans.jpg" alt="Fans & pump curve editor"> | <img src="docs/images/app-aio-screen.jpg" alt="AIO screen page"> |
| **Fans & pump** — drag your own curve, live RPM | **AIO screen** — live mirror of your pump screen |

## Fans & pump

Control fan hubs and AIO pumps from Linux (which ones: see [Supported hardware](#supported-hardware)):

- **Quiet, Balanced, Performance**, a **custom curve** you drag on a grid, or a fixed speed — following CPU, GPU or
  coolant temperature.
- **Live** fan RPM, pump RPM and coolant temperature, with a marker showing where you are on the curve.
- **Safe by design:** motherboard control stays the default; fans never go below 25 % and the pump below 50 %;
  everything goes to full speed above 90 °C; and LuxWave hands control back to the motherboard when it stops
  (the hardware itself keeps whatever speed it was last given, so this matters).

## AIO screen themes

<p align="center">
  <img src="docs/images/screen-themes.png" alt="The Aurora, Core, Telemetry and Stack screen themes" width="100%">
</p>

Show live CPU/GPU temperatures, load, memory, coolant, pump speed and the clock on your AIO's screen — or your own
picture, GIF or video. Five built-in themes: **Aurora, Core, Telemetry, Stack, Minimal**.

<p align="center">
  <img src="docs/images/app-studio.jpg" alt="Theme studio" width="100%">
</p>

**Theme studio** — design your own:
- Text, gauges, segmented heat-meter bars, shapes, pictures and **GIFs/videos that loop**; animated backgrounds,
  glows, pulses, and colors that follow your lighting and warm up when your PC gets hot.
- Drag & drop with **snap to grid, smart guides** (centre, edges, other elements, mirror positions) and resize handles.
- **Undo / redo**, readable layer names, arrow-key nudging.
- **Preview on 8 AIO screens** (Lian Li, Corsair, NZXT, Thermaltake, MSI — round, square and rectangular).
- **Live on your pump** while you edit.
- **Share themes** as a single `.lxtheme` file, fonts included. Themes are data only — a downloaded theme can never
  run code.

Theme format: [docs/SCREEN-THEMES.md](docs/SCREEN-THEMES.md).

## Supported hardware

| Device | How | What works |
|---|---|---|
| Lian Li Uni Hub SL-Infinity (`0cf2:a102`) | native | static + 12 hardware effects, **fan speed curves, live RPM** |
| Lian Li Strimer Wireless (TX `0416:8040`) | native | static color + **26 animated effects** |
| Lian Li Galahad II LCD — pump ring (`0416:7395`) | native | **11 hardware effects**, up to 4 colors |
| Lian Li Galahad II LCD — **pump** | native | **pump speed curves, live RPM, coolant temperature** |
| Lian Li Galahad II LCD — **480×480 screen** | native | live themes, pictures, GIFs, video |
| Lian Li Uni Hub SL, AL, SL V2, AL V2 (`0cf2:a100`, `a101`, `a103`–`a105`) | OpenRGB + native | lighting via OpenRGB · **fan control: experimental** (commands from [uni-sync](https://github.com/EightB1ts/uni-sync)) — please report! |
| MSI Mystic Light "761" boards (`0db0:0076`), incl. onboard LEDs | native | hardware effects (tested on MS-7E49) |
| Keyboards, mice, RAM, GPUs, … | via [OpenRGB](https://openrgb.org) | whatever OpenRGB supports |

Why native drivers for some devices? OpenRGB doesn't support the Strimer Wireless or the Galahad II LCD,
and its MSI X870 driver turns the onboard (dragon) LEDs off. LuxWave runs its own private OpenRGB instance
with those detectors switched off, so the two never fight — and your own OpenRGB setup is untouched.

## Supported distros

LuxWave is Python + GTK 4, so there's nothing to compile — it runs on any distro with **Python 3.11+,
GTK 4.12+ and libadwaita 1.5+**. Every change is automatically tested on:

| Distro | Status |
|---|---|
| Arch Linux / Omarchy / EndeavourOS / Manjaro | ✅ tested in CI · daily-driven by the developer |
| Ubuntu 24.04+ / Pop!\_OS / Linux Mint 22+ | ✅ tested in CI |
| Debian 13 (trixie)+ | ✅ tested in CI |
| Fedora 40+ | ✅ tested in CI (AIO screen needs RPM Fusion's full `ffmpeg`) |
| openSUSE Tumbleweed, others | should work — please report back |

## Install

Download the package for your distro from the **[latest release](https://github.com/leventeberry/luxwave/releases/latest)**:

| Distro | Package | Install |
|---|---|---|
| Arch, Omarchy, EndeavourOS, CachyOS, Manjaro | `luxwave-*.pkg.tar.zst` | `sudo pacman -U ./luxwave-*.pkg.tar.zst` |
| Ubuntu 24.04+, Pop!\_OS, Mint 22+ | `luxwave_*_ubuntu24.04_amd64.deb` | `sudo apt install ./luxwave_*.deb` |
| Debian 13+ | `luxwave_*_debian13_amd64.deb` | `sudo apt install ./luxwave_*.deb` |
| Fedora | `luxwave-*.rpm` | `sudo dnf install ./luxwave-*.rpm` |
| anything else | PyPI | `pipx install --system-site-packages luxwave-rgb` (needs GTK 4, libadwaita, PyGObject from your distro, plus the udev rules below) |

Packages install the launcher entry, the `luxwave` command and the udev rules (so no root is needed to run it).
For keyboards, mice and RAM also install **OpenRGB** from your distro. Fedora: the AIO screen needs the full
`ffmpeg` from RPM Fusion (`sudo dnf swap ffmpeg-free ffmpeg --allowerasing`).

<details><summary><b>From source</b> (for development)</summary>

```bash
# Arch: sudo pacman -S git python-gobject gtk4 libadwaita python-cairo python-hidapi python-pyusb ffmpeg openrgb
# Ubuntu/Debian: sudo apt install git python3-venv python3-gi python3-gi-cairo gir1.2-gtk-4.0 gir1.2-adw-1 libusb-1.0-0 ffmpeg
git clone https://github.com/leventeberry/luxwave && cd luxwave
python3 -m venv --system-site-packages .venv
.venv/bin/pip install -r requirements.txt
sudo cp 60-luxwave.rules /etc/udev/rules.d/ && sudo udevadm control --reload && sudo udevadm trigger
tools/install-desktop.sh          # adds LuxWave to your app launcher
```
</details>

## Using LuxWave

- **Console** — your PC and every device. Click a device to open it; the Look dock at the bottom changes everything
  at once, and **Sync all** brings any device with its own look back in line.
- **Lighting** — one look for all devices. Opening a single device and changing it gives it its own look until you
  next change **Lighting** (All devices).
- **Fans & pump** — pick a preset or drag your own curve for each fan port and the pump.
- **AIO screen** — choose a theme, your own picture/GIF/video, or the logo; **Edit in Theme studio** to design one.
- **Identify** (on a device's page) flashes it white so you can see which lights it is.
- Command line: `luxwave detect` lists hardware · `luxwave apply` applies the saved look.

**Strimer Wireless:** messages include your Strimer's pairing IDs, which can't be read over USB yet.
Enter them on the Strimer's page (see [docs/strimer-wireless.md](docs/strimer-wireless.md)).

## Your device isn't supported?

Open LuxWave → pick the device under **Not supported yet** → **Request support**. You'll see exactly what is
shared (USB IDs, names, HID descriptors — no serial numbers) before anything is sent.

### How device support works

LuxWave's developer can't own every device, so **the person who asks is the tester**:

1. **Already supported by OpenRGB?** Then it works today — just install OpenRGB and LuxWave picks it up.
2. **A close relative of a supported device?** It often needs only small changes. These ship marked
   **experimental** until someone confirms they work: you'll see an *Experimental* badge and a
   **Report how it worked** button that opens a ready-to-send GitHub issue.
3. **Something new?** If you also have Windows, record what the vendor's app sends (about 15 minutes —
   [docs/CAPTURING.md](docs/CAPTURING.md)) and attach it to your request. We decode it, send you a test
   version, and you tell us what happens. A couple of rounds usually gets it working.

Test drivers never send firmware updates or write to the device's memory. Experimental **fan control** is
off until you turn it on for that device, and then keeps the same safety rules as everything else
(speed floors, full speed above 90 °C, hand-back to the motherboard). Requests with the most 👍 get looked at first.

## Getting help

Menu → **Get help** shows quick fixes for common problems, then lets you **ask a question**
([Discussions](https://github.com/leventeberry/luxwave/discussions)) or **report a bug** with your system info
filled in for you.

## Roadmap

What's coming in each version: [ROADMAP.md](ROADMAP.md). What changed: [CHANGELOG.md](CHANGELOG.md) and
[Releases](https://github.com/leventeberry/luxwave/releases).

## Contributing

Pull requests welcome — see [CONTRIBUTING.md](CONTRIBUTING.md). Run the checks with
`.venv/bin/ruff check . && .venv/bin/python -m pytest` (no hardware needed: drivers are tested byte by byte
against fakes).

- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — how the app is built and how to add a driver
- Protocol notes: [SL-Infinity](docs/sl-infinity.md) · [Strimer Wireless](docs/strimer-wireless.md) ·
  [Galahad II LCD](docs/ga2-lcd.md) · [MSI Mystic Light](docs/msi-mystic-light.md)
- `captures/` — filtered USB captures (lighting devices only) · `tools/` — reverse-engineering helpers

LED safety: Lian Li hardware is limited to R+G+B ≤ 460 per LED (manufacturer limit); drivers enforce it.
Security issues: please report privately — see [SECURITY.md](SECURITY.md).

## Support the project

LuxWave is free and open source. If it saves you a reboot into Windows, you can **[sponsor it on GitHub](https://github.com/sponsors/leventeberry)** ♥ (also in the app: Menu → Support LuxWave).

## License

[GPL-3.0-or-later](LICENSE). Not affiliated with Lian Li, MSI, Razer or OpenRGB; product names are their owners'
trademarks and are used only to say what hardware is supported.
