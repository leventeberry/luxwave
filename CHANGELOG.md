# Changelog

All notable changes to LuxWave. Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
versions: [Semantic Versioning](https://semver.org/) (0.x = beta: things may still change between versions).

**Every pull request adds a line under "Unreleased"** in plain words a user would understand.
When a version ships, "Unreleased" becomes that version and these notes become the GitHub release notes.

## [Unreleased]

### Added
- Three new built-in screen themes: **Core** (CPU temperature in a glowing ring), **Telemetry** (level-meter bars
  that turn amber and red) and **Stack** (big two-tone clock), with their own fonts (Space Grotesk, JetBrains Mono).
  Sized to read from across the room; they use your lighting color and only warm to amber and red when it gets hot.
- New color mode "Lighting color → hot": your lighting color below 60 °C, amber by 80 °C, red by 95 °C.
- Segmented bars can be heat meters (`"color": "temperature"`): every block shows the temperature it stands for.
- Themes: letter spacing, segmented level-meter bars with warning colors, dotted rotating rings, CPU clock speed
  (`cpu.freq`), and an optional fixed accent color per theme (or follow your lighting).
- Theme editor: grid display, snap to grid, and smart guides that line elements up with the screen's
  center and edges, with other elements, and with the mirror position of another element. Hold Alt to
  place freely. Arrow keys nudge (Shift = 10 px), Delete removes, Ctrl+D duplicates.
- Theme editor: "Preview on" any of 8 AIO screens (Lian Li, Corsair, NZXT, Thermaltake, MSI) — round screens
  show what gets cut off, low-resolution screens look as sharp as they really are.

### Changed
- Every effect has its own preview animation on every device (Runway, Tide, Stack, Neon, Tunnel, Staggered,
  Color ring, Chase, Ticker tape, Fluctuation, Transmit, Starry night…), and devices can swap in a preview made
  from a capture of the real thing.
- Strimer Wireless: 26 animated effects (Rainbow wave, Meteor, Twinkle, Ripple, Ping-pong, Hourglass, …) with
  speed control, sent over the wireless link the same way L-Connect does. They use L-Connect's built-in colors.
- Every Strimer effect has its own preview animation (Ping-pong bounces, Hourglass fills and drains, Shock wave
  bursts from the middle, …), shown in a multi-color palette because they use built-in colors.
- Galahad II LCD pump ring: every effect now runs in the pump itself (nothing has to keep running), and it
  gained 7 new effects — Runway, Meteor, Ticker tape, Fluctuation, Transmit, Starlight and Starry night —
  with up to 4 colors, speed and brightness. Rainbow is now a real wave around the ring.
- New default Aurora layout: bigger clock and numbers, everything centred; the CPU gauge no longer hides
  on PCs without a graphics card.

### Changed
- The All devices page no longer has an Identify button (it would just flash everything); each device's page still does.

### Added
- "How device support works" in the README, a step-by-step USB capture guide (docs/CAPTURING.md), and a
  device request form that asks for what's needed up front.

### Fixed
- Fonts bundled with a theme were ignored when the font file holds several styles (variable fonts).
- Motherboard and fan hub always use Linux's standard HID driver (hidraw), on every distro and with the
  newest hidapi. Before, installs that got hidapi from pip used libusb, which takes the device away from the kernel.

## [0.1.0] — first public beta

### Lighting
- Auto-detects your hardware; one "All devices" look, or give any device its own look.
- Native drivers: Lian Li Uni Hub SL-Infinity (static + 12 hardware effects), Lian Li Strimer Wireless
  (static color), Galahad II LCD pump ring (static, breathing, color cycle), MSI Mystic Light 761 boards
  including the onboard LEDs.
- Keyboards, mice, RAM and everything else OpenRGB supports, through a private built-in OpenRGB server.
- Background engine keeps effects running after the window closes; optional start at login.
- Identify button flashes a device white so you can find it.

### AIO screen (Galahad II LCD, 480×480)
- Live themes with CPU/GPU temperature and load, memory and clock (Aurora and Minimal built in).
- Your own picture, GIF or video.
- Theme editor: drag & drop text, gauges (with their number), bars, shapes, pictures and looping
  GIFs/videos; animated backgrounds; live preview on the real screen.
- Share themes as `.lxtheme` files (data only — themes can't run code).
- Brightness and rotation.

### Help
- "Request support" for unrecognized devices builds a privacy-safe report (no serial numbers).
- Menu → Get help: quick fixes, then ask a question or report a bug with system info filled in.
- Menu → Support LuxWave (tip jar).

### Under the hood
- 67 automated tests, run on Arch, Ubuntu 24.04, Debian 13 and Fedora for every change.

[Unreleased]: https://github.com/leventeberry/luxwave/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/leventeberry/luxwave/releases/tag/v0.1.0
