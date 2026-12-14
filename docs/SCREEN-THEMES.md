# LuxWave screen themes (format v1)

A **screen theme** describes what an LCD screen shows: layout, colors, fonts, animation and which live
values (temperatures, load, time …) go where. LuxWave draws it ~24 times a second with live data.

Themes are **data only** — JSON plus images/fonts. No scripts, so a downloaded theme can't run code.

## Package

Either a folder or a `.lxtheme` file (a zip of that folder):

```
my-theme/
  theme.json          required
  preview.png         optional, shown in the theme gallery (any size, square looks best)
  assets/…            optional images (PNG/JPG/SVG), animated GIFs, short videos (MP4/WebM/MOV) and fonts (TTF/OTF)
```

Install: LuxWave → AIO screen → **Import theme…**, or copy the folder to `~/.config/luxwave/themes/`.

## theme.json

```json
{
  "format": 1,
  "id": "my-theme",
  "name": "My Theme",
  "author": "you",
  "version": "1.0",
  "size": 480,
  "accent": "#33e1ff",            // optional: fixed accent; leave out to follow the lighting color
  "background": { "color": "#09090d", "image": "assets/bg.png",
                  "glow": { "color": "accent", "strength": 0.28, "speed": 0.25 } },
  "elements": [ … drawn in order, later ones on top … ]
}
```

`size` is the design size; themes are scaled to the real screen (most are 480×480).
Coordinates are in that design space, origin top-left.

### Colors
- `"#rrggbb"` or `"#rrggbbaa"`
- `"accent"` — follows the user's current lighting color
- `"temperature"` — cyan → green → amber → red, driven by the element's `value` (°C)

### Values (live data)
| Key | Meaning |
|---|---|
| `cpu.temp`, `cpu.load` | CPU temperature °C, load % |
| `cpu.freq` | CPU clock, GHz (fastest core) |
| `gpu.temp`, `gpu.load`, `gpu.name` | GPU temperature °C, load %, short name |
| `ram.used` | memory in use % |
| `time`, `date` | use in text with a format, see below |

Missing sensors give `null`; text shows `--` and gauges stay empty.

### Text placeholders
Any `text` may contain `{value}` placeholders with an optional Python-style number format:
`"{cpu.temp:.0f}°"`, `"{gpu.load:.0f}% load"`, `"{time:%H:%M}"`, `"{date:%A · %d %B|upper}"`.
`|upper` / `|lower` change case.

### Elements

Common fields: `type`, `x`, `y`, `opacity` (0–1, default 1), `visible_if` (a value key; element hidden when
that value is missing — e.g. hide GPU gauge on machines without a GPU).

| type | fields |
|---|---|
| `text` | `text`, `size`, `font` (family or `assets/…ttf`), `weight` (`normal`/`bold`), `color`, `align` (`left`/`center`/`right`), `letter_spacing` (px, may be negative) |
| `gauge` | `value`, `min`, `max`, `radius`, `thickness`, `start` (deg, 0 = right, clockwise), `sweep` (deg), `track` (color), `color` (color, or `{"from": c1, "to": c2}` gradient), `glow` (true/false), `smoothing` (0–1), `show_value` (number in the middle), `label` (caption under it; default from `value`), `text_color` |
| `bar` | `value`, `min`, `max`, `w`, `h`, `track`, `color`, `smoothing`; level meter: `segments` (count), `gap`, `corner`, `warn` / `danger` (values above which lit blocks turn `warn_color` / `danger_color`, default amber / red); `"color": "temperature"` colors each block by the temperature it stands for |
| `image` | `src` (`assets/…`; a GIF or video loops on its own), `w`, `h`, `fit` (`cover`/`contain`) |
| `circle` | `radius`, `color`, `fill` (true) or `thickness`; `dash` (e.g. `[1.5, 7]` = dotted ring), `spin` (degrees per second) |

### Animation
Any element may have `"pulse": {"speed": 1.5, "amount": 0.15}` (opacity breathing). Values with `smoothing`
glide toward new readings instead of jumping (0 = instant, 0.9 = very smooth; default 0.85).

## Planned (not in v1 yet)
More value keys (fan/pump RPM, network, disk), per-element rotation/scaling animations.

## Fonts
Bundle `.ttf`/`.otf` files in `assets/` and reference them in `font`. Variable fonts work (bold uses the
font's Bold instance). Include the font's license file (e.g. `OFL.txt`) next to it when you share a theme.

## Color values
`"#rrggbb"` / `"#rrggbbaa"`, `"accent"` (lighting color, or the theme's `accent`), `"heat"` (accent below 60 °C, amber by 80 °C, red by 95 °C — follows the element's `value`), `"temperature"` (cool blue → green → amber → red), or a gradient `{"from": …, "to": …}`.
