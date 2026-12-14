# Luxwave architecture

Luxwave controls RGB lighting on Linux. It is not tied to one PC: hardware is detected at startup and each
device is handled by a driver.

## Layers
| Layer | File | Job |
|---|---|---|
| Detection | `luxwave/detect.py` | Scans USB (sysfs, no root) and motherboard DMI, matches drivers, flags unclaimed RGB-looking devices |
| Native drivers | `luxwave/drivers/*.py` | Our own reverse-engineered protocols (MSI 761, SL-Infinity hub, Galahad II LCD ring, Strimer Wireless) |
| OpenRGB bridge | `luxwave/drivers/openrgb_bridge.py` | Runs a **private headless OpenRGB server** (own config dir, port 6743) and wraps its devices (keyboards, mice, RAM, GPUs …) |
| State | `luxwave/state.py` | `~/.config/luxwave/state.json`: sync flag, shared look, per-device look, names, options |
| Worker | `luxwave/worker.py` | Writes to hardware off the UI thread; coalesces rapid changes per device |
| UI | `luxwave/ui/` | GTK4 + libadwaita window, animated effect previews |
| CLI | `python -m luxwave detect` / `apply` | `apply` is what "Apply lighting at login" runs (systemd user unit) |

## Shared effect vocabulary
`EFFECTS` in `drivers/base.py` (static, breathing, rainbow, spectrum, meteor, …). Each device lists the ones it
supports. The **All devices** page lists only effects every device has; each device page lists its own effects. Changing a device gives it its own ("custom") look until "Use All devices look" is pressed.

## Adding hardware
1. Write a `Device` subclass with `match(usb, board)`, `effects`, `max_colors`, `apply(state)`.
2. List it in `drivers/__init__.py`.
3. If OpenRGB also has a detector for it, list that name in `openrgb_detectors` so the bridge skips it
   (OpenRGB's MSI init turns the onboard LEDs off, for example).

## Unsupported devices
Unclaimed USB devices are flagged if OpenRGB's udev rules know them or they come from an RGB vendor and expose a
vendor HID page. **Request support** shows a privacy-safe report (no serials) and opens a pre-filled GitHub issue.

## Known gaps
- Strimer pairing IDs must be entered by hand (from an L-Connect capture) until pairing discovery is decoded.
- Pump ring and Strimer: static color only; their animated effects aren't decoded yet.
- Hub fan count per port defaults to 4 (L-Connect's setting); users can set the real number.
