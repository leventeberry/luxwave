# LuxWave

**RGB lighting control for Linux** — one good-looking app for your fans, motherboard, AIO, cables,
RAM, keyboard and mouse. Built for people who moved their gaming PC to Linux and found their
lights stuck on one color.

- **Auto-detects your hardware**: no config files, no wiring diagrams.
- **Native drivers** for hardware nothing else on Linux supports (reverse engineered from USB captures).
- **Everything OpenRGB supports** (1,200+ devices) through a built-in bridge.
- **One look everywhere**, or give any device its own look.
- **Effects run on the hardware** — smooth, and nothing has to keep running.
- **Re-applies your lighting at login** (menu → Start LuxWave at login); a small background engine keeps animations running after you close the window.
- **Unsupported device?** One click builds a privacy-safe support request.
- **Need help?** Menu → Get help: quick fixes, then ask a question or report a bug with your system info filled in.
- **AIO screen themes**: live CPU/GPU temps, load, memory and clock. Design your own in the built-in
  **theme editor** (drag & drop, live on the real screen) and share them as `.lxtheme` files —
  see [docs/SCREEN-THEMES.md](docs/SCREEN-THEMES.md).

> Status: early beta. Works on the developer's machine; your hardware reports make it better.

## Supported hardware

| Device | How | Status |
|---|---|---|
| Lian Li Uni Hub SL-Infinity (`0cf2:a102`) | native | static + 12 hardware effects |
| Lian Li Strimer Wireless (TX `0416:8040`) | native | static color (effects in progress) |
| Lian Li Galahad II LCD AIO pump ring (`0416:7395`) | native | static, breathing, color cycle |
| Lian Li Galahad II LCD AIO **screen** (480×480) | native | live stat themes, your own image/GIF/video (needs ffmpeg) |
| MSI Mystic Light "761" boards (`0db0:0076`), incl. onboard LEDs | native | hardware effects; tested on MS-7E49 |
| Keyboards, mice, RAM, GPUs, … | via [OpenRGB](https://openrgb.org) | whatever OpenRGB supports |

Why native drivers for some devices? OpenRGB doesn't support the Strimer Wireless or the Galahad II LCD,
and its MSI X870 driver turns the onboard (dragon) LEDs off. LuxWave runs its own private OpenRGB instance
with those detectors switched off, so the two never fight — and your own OpenRGB setup is untouched.

## Install (from source)

Needs Python 3.11+, GTK 4, libadwaita ≥ 1.5, PyGObject. Optional: OpenRGB (for keyboards, mice, RAM, …).

Arch / Omarchy:
```bash
sudo pacman -S python-gobject gtk4 libadwaita python-hidapi python-pyusb ffmpeg openrgb
```

```bash
git clone https://github.com/leventeberry/luxwave && cd luxwave
python3 -m venv --system-site-packages .venv
.venv/bin/pip install -r requirements.txt
sudo cp 60-luxwave.rules /etc/udev/rules.d/ && sudo udevadm control --reload && sudo udevadm trigger
tools/install-desktop.sh          # adds LuxWave to your app launcher
```

Run it from your launcher, or `.venv/bin/python -m luxwave`.
Command line: `python -m luxwave detect` (list hardware) · `python -m luxwave apply` (apply saved look).

**Strimer Wireless:** messages include your Strimer's pairing IDs, which can't be read over USB yet.
Enter them on the Strimer's page (see `docs/strimer-wireless.md` for how to find them).

## Your device isn't supported?

Open LuxWave → pick the device under **Not supported yet** → **Request support**. You'll see exactly what is
shared (USB IDs, names, HID descriptors — no serial numbers) before anything is sent.
If you also run Windows, USB captures of the vendor app make support much faster: see `docs/WINDOWS-TODO.md`.

## For contributors

See [CONTRIBUTING.md](CONTRIBUTING.md). Checks: `.venv/bin/ruff check . && .venv/bin/python -m pytest`
(no hardware needed — drivers are tested byte by byte against fakes).

- `docs/ARCHITECTURE.md` — how the app is built and how to add a driver
- `docs/sl-infinity.md`, `docs/strimer-wireless.md`, `docs/ga2-lcd.md`, `docs/msi-mystic-light.md` — protocol notes
- `captures/` — filtered USB captures (lighting devices only) with `captures/NOTES.md`
- `tools/` — USB probe, MSI settings dump/replay, and Windows capture helper used for reverse engineering

LED safety: Lian Li hardware is limited to R+G+B ≤ 460 per LED (manufacturer limit); drivers enforce it.

## Support the project

LuxWave is free and open source. If it saves you a reboot into Windows, Menu → **Support LuxWave** has a
tip jar. Security issues: see [SECURITY.md](SECURITY.md).

## License

GPL-3.0-or-later. Not affiliated with Lian Li, MSI, Razer or OpenRGB; product names are their owners' trademarks
and are used only to say what hardware is supported.
