# Changelog

All notable changes to LuxWave. Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
versions: [Semantic Versioning](https://semver.org/) (0.x = beta: things may still change between versions).

**Every pull request adds a line under "Unreleased"** in plain words a user would understand.
When a version ships, "Unreleased" becomes that version and these notes become the GitHub release notes.

## [Unreleased]

### Fixed
- Theme studio: switching **Live on pump** off now puts back what the screen showed before.

### Changed
- **New look:** a console-style interface — dot-grid backdrop with a glow in your lighting color, a live status bar
  (temperatures, pump and fan speeds), animated page changes, and a Console home that shows your PC with every
  device connected to it.
- **Fans & pump:** an L-Connect-style curve grid — drag points, add or remove them, or start from Quiet / Balanced /
  Performance; live RPM gauge and a marker showing where you are on the curve right now.
- **Device pages:** a live animated drawing of each device in its current look (fans by port, pump ring, Strimer
  cables, motherboard zones, RAM, keyboard, mouse), Lighting / Fans / Settings tabs, and a new color picker
  (hue ring, color slots, swatches, hex code).
- **AIO screen page:** a big live mirror of your pump screen in a device frame, theme cards with live thumbnails,
  and brightness / rotation chips.
- **Theme studio:** the editor redesigned like a design tool — tool strip, layers with live values, the canvas inside
  a pump-screen bezel with resize handles, a grouped inspector, and a bottom bar for preview screen, grid, snapping,
  guides and Live on pump. **Undo / redo** (Ctrl+Z / Ctrl+Shift+Z).

### Changed
- Theme editor: layers have readable names (Clock, CPU temperature, CPU load ring…) instead of codes, and you
  can rename any layer.

### Added
- **Fans & pump:** control the Lian Li hub's fan ports and the Galahad II pump from Linux — Quiet, Balanced,
  Performance (following CPU, GPU or coolant temperature) or a fixed speed. Live fan RPM, pump RPM and coolant
  temperature. Safe by design: motherboard control stays the default, fans never go below 25 % and the pump below
  50 %, everything goes to full speed above 90 °C, and LuxWave hands control back to the motherboard when it stops.
- Screen themes can show coolant temperature, pump speed, fan speeds and CPU clock; Core, Telemetry and Stack now
  show Liquid and Pump as originally designed.

### Added
- Menu → Support LuxWave opens GitHub Sponsors; the repo has a Sponsor button.

## [0.1.1] — installable package

### Added
- LuxWave installs like a normal app: a `luxwave` command, launcher entry, icon and udev rules.
- Arch Linux (AUR) package: `yay -S luxwave`.

## [0.1.0] — first public beta

### Lighting
- Auto-detects your hardware. One **All devices** look for everything, or give any device its own look —
  changing All devices brings everything back in sync.
- **Lian Li Uni Hub SL-Infinity:** static + 12 hardware effects, up to 4 colors.
- **Lian Li Galahad II LCD pump ring:** 11 effects running in the pump itself (Rainbow wave, Color cycle,
  Breathing, Runway, Meteor, Ticker tape, Fluctuation, Transmit, Starlight, Starry night, Static), up to 4 colors.
- **Lian Li Strimer Wireless:** static color + 26 animated effects with speed control (built-in colors).
- **MSI Mystic Light 761 boards**, including the onboard (dragon) LEDs.
- **Keyboards, mice, RAM** and everything else OpenRGB supports, through a private built-in OpenRGB server.
- Every effect has its own animated preview. Background engine keeps things running after the window closes;
  optional start at login. Identify flashes a device white.

### AIO screen (Galahad II LCD, 480×480)
- Live themes: **Aurora**, **Core**, **Telemetry**, **Stack**, **Minimal** — CPU/GPU temperature and load,
  memory, CPU clock, time and date, in your lighting color, warming to amber and red when hot.
- Your own picture, GIF or video. Brightness and rotation.
- **Theme editor:** drag & drop text, gauges (with their number), segmented heat-meter bars, shapes, pictures
  and looping GIFs/videos; animated backgrounds; grid, snap to grid and smart guides (center, edges, other
  elements, mirror positions); arrow-key nudging; preview on 8 AIO screens; live on the real screen while you edit.
- Share themes as `.lxtheme` files with their own fonts — data only, so a theme can't run code.

### Help
- **Request support** for unrecognized devices builds a privacy-safe report (no serial numbers);
  [how device support works](https://github.com/leventeberry/luxwave#how-device-support-works).
- Menu → **Get help**: quick fixes, then ask a question or report a bug with system info filled in.
- Menu → **Support LuxWave** (tip jar).

### Under the hood
- Motherboard and fan hub use Linux's standard HID driver (hidraw) on every distro.
- 120 automated tests, run on Arch, Ubuntu 24.04, Debian 13 and Fedora for every change.

[Unreleased]: https://github.com/leventeberry/luxwave/compare/v0.1.1...HEAD
[0.1.1]: https://github.com/leventeberry/luxwave/releases/tag/v0.1.1
[0.1.0]: https://github.com/leventeberry/luxwave/releases/tag/v0.1.0
