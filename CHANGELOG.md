# Changelog

All notable changes to LuxWave. Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
versions: [Semantic Versioning](https://semver.org/) (0.x = beta: things may still change between versions).

**Every pull request adds a line under "Unreleased"** in plain words a user would understand.
When a version ships, "Unreleased" becomes that version and these notes become the GitHub release notes.

## [Unreleased]

### Added
- **The whole app adapts to its window.** Columns stack, buttons and colours wrap, the console map rearranges, and in
  small windows the sidebar folds away behind a button. Theme studio adapts too.

### Fixed
- **Scrolling in tiled or small windows:** pages could be wider than the window, which pushed the scrollbar and window
  buttons off the edge, and the Console didn't scroll at all. Every page now fits and scrolls.
- The mouse wheel scrolls the page instead of changing the slider under the pointer, and changing a setting no longer
  jumps back to the top of the page.
- **Lightning** no longer just blinks: RAM, keyboards and mice without a real lightning mode used OpenRGB's
  "Flashing". LuxWave now draws real lightning on them — a dark sky, sudden strikes with a flicker and afterglow.
- **Starlight** on RAM no longer uses "Random Flicker" (its own colours); LuxWave draws soft, independent twinkles
  in your colours. On the AIO pump ring, Starlight now uses the effect that keeps your colours.
- Devices without lightning or starlight (like fan hubs) now fall back to a calm look in your colour instead of rainbow.
- The app's previews of lightning and starlight now show exactly what the LEDs do.

## [0.2.2] — correct coolant temperature

### Fixed
- **Coolant temperature was wrong** on the Galahad II LCD: LuxWave read it as one number, which kept it near
  26–30 °C whatever the real temperature (ours read 28.9 °C when the coolant was 33 °C). It now reads whole degrees
  and tenths, and shows nothing when the cooler has no reading. Curves that follow the coolant now really follow it.
- Experimental Uni Hub fan control now sends what L-Connect sends: feature reports and the plain duty %
  (at least 10 % on the V2 hubs), instead of uni-sync's output reports and RPM formula.

### Added
- Experimental Uni Hubs show **live fan RPM**; added the SL Redragon edition and the SL-Infinity N.
- Thanks to [FanControl.LianLi](https://github.com/lewisgibson/FanControl.LianLi) for its detailed protocol notes.

## [0.2.1] — safer fan hand-back, more fan hubs

### Added
- **Experimental fan control for the Lian Li Uni Hub SL, AL, SL V2, AL V2 and SL V2 v0.5** (lighting for these
  already works through OpenRGB). The commands come from [uni-sync](https://github.com/EightB1ts/uni-sync).
  LuxWave leaves these hubs alone until you turn experimental control on, on the Fans & pump page.
- **Report how it worked:** experimental devices get a button that opens a prefilled GitHub issue
  (no serial numbers or personal data).

### Fixed
- **Fan hand-back on hub ports 2–4:** LuxWave sent the wrong "follow the motherboard" byte for ports 2–4
  (only port 1 was right), so those fans could keep their last speed after LuxWave let go. Verified on real hardware.
- The app no longer crashes if the lighting look changes while the AIO screen page is open.
- Fans & pump: with two fan hubs, tabs are named after their hub, and the tab row scrolls instead of widening the window.

## [0.2.0] — fans, curves and a whole new look

### Fans & pump (new)
- Control the Lian Li hub's fan ports and the Galahad II pump from Linux: **Quiet, Balanced, Performance**, a
  **custom curve** you draw on an L-Connect-style grid, or a fixed speed — following CPU, GPU or coolant temperature.
- Live fan RPM, pump RPM and coolant temperature, with a marker showing where you are on the curve right now.
- Safe by design: motherboard control stays the default, fans never go below 25 % and the pump below 50 %,
  everything goes to full speed above 90 °C, and LuxWave hands control back to the motherboard when it stops.

### A whole new look
- **Console:** your PC with every device connected to it by glowing lines, live temperatures, and quick look
  controls for everything.
- Dot-grid backdrop with a glow in your lighting color, a live status bar (temperatures, pump and fan speeds),
  animated page changes, Space Grotesk and JetBrains Mono.
- **Device pages:** a live animated drawing of each device in its current look (fans by port, pump ring, Strimer
  cables, motherboard zones, RAM, keyboard, mouse), Lighting / Fans / Settings tabs, and a new color picker
  (hue ring, color slots, swatches, hex code).
- **AIO screen page:** a big live mirror of your pump screen, theme cards with live thumbnails, brightness and
  rotation.

### Theme studio
- Redesigned like a design tool: tool strip, layers with live values and readable names (rename any layer),
  the canvas inside a pump-screen bezel with resize handles, and a bottom bar for preview screen, grid, snapping,
  guides and Live on pump.
- **Undo / redo** (Ctrl+Z / Ctrl+Shift+Z).
- Themes can show coolant temperature, pump speed, fan speeds and CPU clock; Core, Telemetry and Stack now show
  Liquid and Pump.

### Fixed
- Switching **Live on pump** off puts back what the screen showed before.
- No more false "OpenRGB is running" warning about LuxWave's own OpenRGB.

### Support
- Menu → Support LuxWave opens GitHub Sponsors; the repo has a Sponsor button. ♥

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

[Unreleased]: https://github.com/leventeberry/luxwave/compare/v0.2.2...HEAD
[0.2.2]: https://github.com/leventeberry/luxwave/releases/tag/v0.2.2
[0.2.1]: https://github.com/leventeberry/luxwave/releases/tag/v0.2.1
[0.2.0]: https://github.com/leventeberry/luxwave/releases/tag/v0.2.0
[0.1.1]: https://github.com/leventeberry/luxwave/releases/tag/v0.1.1
[0.1.0]: https://github.com/leventeberry/luxwave/releases/tag/v0.1.0
