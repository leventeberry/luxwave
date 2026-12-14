# Changelog

All notable changes to LuxWave. Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
versions: [Semantic Versioning](https://semver.org/) (0.x = beta: things may still change between versions).

**Every pull request adds a line under "Unreleased"** in plain words a user would understand.
When a version ships, "Unreleased" becomes that version and these notes become the GitHub release notes.

## [Unreleased]

### Changed
- The All devices page no longer has an Identify button (it would just flash everything); each device's page still does.

### Added
- "How device support works" in the README, a step-by-step USB capture guide (docs/CAPTURING.md), and a
  device request form that asks for what's needed up front.

### Fixed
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
