"""Screen themes (format v1, see docs/SCREEN-THEMES.md): load, install and draw.

Themes are data only (JSON + images/fonts). Nothing in a theme is ever executed.
"""
import ctypes
import ctypes.util
import io
import json
import math
import os
import re
import shutil
import subprocess
import time
import zipfile

from ..state import DIR as CONFIG_DIR

BUILTIN = os.path.join(os.path.dirname(__file__), "builtin")
USER = os.path.join(CONFIG_DIR, "themes")
FORMAT = 1
MAX_PACKAGE = 50 * 1024 * 1024
DEFAULT_ID = "aurora"


class ThemeError(Exception):
    pass


class Theme:
    def __init__(self, folder, data=None):
        """data: build a theme in memory (e.g. one picture filling the screen) instead of reading theme.json."""
        self.folder = folder
        self.data = data
        if data is None:
            try:
                with open(os.path.join(folder, "theme.json")) as f:
                    self.data = json.load(f)
            except (OSError, ValueError) as e:
                raise ThemeError(f"can't read theme.json: {e}")
        if self.data.get("format") != FORMAT:
            raise ThemeError(f"unsupported theme format {self.data.get('format')!r} (this LuxWave reads {FORMAT})")
        if not isinstance(self.data.get("elements"), list):
            raise ThemeError("theme.json needs an \"elements\" list")
        self.id = _safe_id(self.data.get("id") or os.path.basename(folder))
        self.name = str(self.data.get("name") or self.id)
        self.author = str(self.data.get("author") or "")
        self.builtin = os.path.abspath(folder).startswith(os.path.abspath(BUILTIN))

    def asset(self, rel):
        """Resolve an asset path inside the theme folder only (no ../ escapes)."""
        full = os.path.realpath(os.path.join(self.folder, rel))
        if not full.startswith(os.path.realpath(self.folder) + os.sep):
            raise ThemeError(f"asset outside theme folder: {rel}")
        return full


def _safe_id(s):
    s = re.sub(r"[^a-z0-9._-]+", "-", str(s).lower()).strip("-.")
    return s or "theme"


def list_themes():
    out = {}
    for base in (BUILTIN, USER):
        if not os.path.isdir(base):
            continue
        for name in sorted(os.listdir(base)):
            folder = os.path.join(base, name)
            if os.path.isfile(os.path.join(folder, "theme.json")):
                try:
                    t = Theme(folder)
                    out[t.id] = t          # user themes may override built-ins with the same id
                except ThemeError:
                    pass
    return list(out.values())


def get_theme(theme_id):
    for t in list_themes():
        if t.id == theme_id:
            return t
    for t in list_themes():
        if t.id == DEFAULT_ID:
            return t
    raise ThemeError("no themes installed")


def import_theme(path):
    """Install a theme from a folder, a theme.json, or a .lxtheme/.zip package. Returns the Theme."""
    os.makedirs(USER, exist_ok=True)
    tmp = os.path.join(USER, ".importing")
    shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(tmp)
    try:
        if os.path.isdir(path):
            src = path
        elif path.endswith(".json"):
            src = os.path.dirname(path)
        else:
            if os.path.getsize(path) > MAX_PACKAGE:
                raise ThemeError("theme package is larger than 50 MB")
            with zipfile.ZipFile(path) as z:
                total = 0
                for info in z.infolist():
                    total += info.file_size
                    name = os.path.normpath(info.filename)
                    if name.startswith("..") or os.path.isabs(name) or total > MAX_PACKAGE:
                        raise ThemeError("unsafe or oversized file in theme package")
                z.extractall(tmp)
            # allow either files at top level or one wrapping folder
            entries = [e for e in os.listdir(tmp) if not e.startswith("__MACOSX")]
            src = os.path.join(tmp, entries[0]) if len(entries) == 1 and os.path.isdir(
                os.path.join(tmp, entries[0])) else tmp
        theme = Theme(src)
        dest = os.path.join(USER, theme.id)
        if os.path.abspath(src) != os.path.abspath(dest):
            shutil.rmtree(dest, ignore_errors=True)
            shutil.copytree(src, dest, ignore=shutil.ignore_patterns("__MACOSX", ".*"))
        return Theme(dest)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ------------------------------------------------------------------ rendering

def flat_values(stats):
    """Stats.values (cpu_temp …) -> theme keys (cpu.temp …)."""
    return {"cpu.temp": stats.get("cpu_temp"), "cpu.load": stats.get("cpu_load"),
            "gpu.temp": stats.get("gpu_temp"), "gpu.load": stats.get("gpu_load"),
            "gpu.name": stats.get("gpu_name") or None, "ram.used": stats.get("ram"),
            "cpu.freq": stats.get("cpu_freq"), **(stats.get("hw") or {})}


def _hex(c):
    c = c.lstrip("#")
    if len(c) == 6:
        c += "ff"
    return tuple(int(c[i:i + 2], 16) / 255 for i in (0, 2, 4, 6))


def temp_color(t):
    stops = [(30, (0.0, 0.85, 1.0)), (55, (0.2, 1.0, 0.55)), (72, (1.0, 0.72, 0.1)), (88, (1.0, 0.18, 0.2))]
    if t is None:
        return (0.5, 0.5, 0.55)
    if t <= stops[0][0]:
        return stops[0][1]
    for (t0, c0), (t1, c1) in zip(stops, stops[1:]):
        if t <= t1:
            k = (t - t0) / (t1 - t0)
            return tuple(a + (b - a) * k for a, b in zip(c0, c1))
    return stops[-1][1]


AMBER, RED = (1.0, 0.70, 0.28), (1.0, 0.24, 0.24)


def heat_mix(base, t):
    """base color below 60 °C, blending to amber by 80 °C and red by 95 °C."""
    if not isinstance(t, (int, float)) or t <= 60:
        return tuple(base)
    if t <= 80:
        k = (t - 60) / 20
        return tuple(b + (a - b) * k for a, b in zip(AMBER, base))
    k = min(1.0, (t - 80) / 15)
    return tuple(a + (r - a) * k for a, r in zip(AMBER, RED))


_PLACEHOLDER = re.compile(r"\{([a-z_.]+)(?::([^}|]*))?(?:\|(upper|lower))?\}")
_fonts_loaded = {}


def _load_font(path):
    """Make a theme's TTF/OTF available to cairo (fontconfig app font). Returns its family name."""
    if path not in _fonts_loaded:
        lib = ctypes.util.find_library("fontconfig")
        if lib:
            ctypes.CDLL(lib).FcConfigAppFontAddFile(None, path.encode())
        family = os.path.splitext(os.path.basename(path))[0].split("-")[0].split("[")[0]
        try:
            out = subprocess.run(["fc-scan", "--format", "%{family[0]}\\n", path], capture_output=True, text=True,
                                 timeout=5, stdin=subprocess.DEVNULL).stdout.split("\n")[0].strip()
            family = out or family
        except (OSError, subprocess.TimeoutExpired):
            pass
        _fonts_loaded[path] = family
    return _fonts_loaded[path]


class Renderer:
    def __init__(self, theme: Theme, accent=(0.63, 0.0, 1.0), rotation=0):
        self.theme = theme
        self.accent = tuple(accent)[:3]
        self.rotation = rotation
        self.shown = {}
        self.images = {}
        self.clips = {}        # animated assets (GIF / video) -> anim.Clip
        self._used = set()
        self.boxes = {}        # element index -> (x, y, w, h) in design space, filled while drawing

    # values
    def _value(self, key, values, smoothing=None, ekey=None):
        v = values.get(key)
        if not isinstance(v, (int, float)):
            return v
        s = 0.85 if smoothing is None else max(0.0, min(0.98, float(smoothing)))
        k = ekey or key
        cur = self.shown.get(k, v)
        cur += (v - cur) * (1 - s)
        self.shown[k] = cur
        return cur

    def _color(self, spec, value=None, default="#ffffff"):
        spec = spec or default
        if spec == "accent":
            own = self.theme.data.get("accent")             # a theme may fix its accent; else lighting color
            return _hex(own) if isinstance(own, str) and own.startswith("#") else (*self.accent, 1.0)
        if spec == "temperature":
            return (*temp_color(value), 1.0)
        if spec == "heat":                                  # lighting color, warming to amber/red when hot
            base = self._color("accent")
            return (*heat_mix(base[:3], value), 1.0)
        return _hex(spec)

    def _format(self, text, values):
        def rep(m):
            key, fmt, case = m.group(1), m.group(2), m.group(3)
            if key in ("time", "date"):
                s = time.strftime(fmt or ("%H:%M" if key == "time" else "%d %B"), time.localtime())
            else:
                v = values.get(key)
                if v is None:
                    s = "--"
                elif fmt and isinstance(v, (int, float)):
                    try:
                        s = format(v, fmt)
                    except ValueError:
                        s = str(v)
                else:
                    s = str(v)
            return s.upper() if case == "upper" else s.lower() if case == "lower" else s
        return _PLACEHOLDER.sub(rep, text)

    def close(self):
        for c in self.clips.values():
            c.close()
        self.clips.clear()

    def _image(self, rel):
        from .anim import Clip, is_animated
        if is_animated(rel or ""):
            try:
                path = self.theme.asset(rel)
            except ThemeError:
                return None
            clip = self.clips.get(path) or self.clips.setdefault(path, Clip(path))
            self._used.add(path)
            return clip.surface()
        if rel in self.images:
            return self.images[rel]
        import cairo
        surf = None
        try:
            path = self.theme.asset(rel)
            if path.lower().endswith(".png"):
                surf = cairo.ImageSurface.create_from_png(path)
            else:
                import gi
                gi.require_version("GdkPixbuf", "2.0")
                from gi.repository import GdkPixbuf
                pb = GdkPixbuf.Pixbuf.new_from_file(path)
                ok, data = pb.save_to_bufferv("png", [], [])
                surf = cairo.ImageSurface.create_from_png(io.BytesIO(data))
        except Exception:
            surf = None
        self.images[rel] = surf
        return surf

    # frame
    def draw(self, cr, size, values, t):
        import cairo
        d = self.theme.data
        design = float(d.get("size") or 480)
        cr.save()
        if self.rotation:
            cr.translate(size / 2, size / 2)
            cr.rotate(math.radians(self.rotation))
            cr.translate(-size / 2, -size / 2)
        cr.scale(size / design, size / design)
        w = h = design
        self._used = set()

        bg = d.get("background", {})
        cr.set_source_rgba(*self._color(bg.get("color"), default="#09090d"))
        cr.paint()
        if bg.get("image"):
            self._draw_image(cr, {"src": bg["image"], "x": 0, "y": 0, "w": w, "h": h, "fit": "cover"})
        glow = bg.get("glow")
        if glow:
            r, g, b, _ = self._color(glow.get("color", "accent"))
            sp = float(glow.get("speed", 0.25))
            gx = w / 2 + math.cos(t * sp) * w * 0.28
            gy = h * 0.62 + math.sin(t * sp * 0.84) * h * 0.18
            rg = cairo.RadialGradient(gx, gy, 0, gx, gy, w * 0.75)
            rg.add_color_stop_rgba(0, r, g, b, float(glow.get("strength", 0.28)))
            rg.add_color_stop_rgba(1, r, g, b, 0)
            cr.set_source(rg)
            cr.paint()

        self.boxes = {}
        for i, el in enumerate(d.get("elements", [])):
            if el.get("visible_if") and values.get(el["visible_if"]) is None:
                continue
            alpha = float(el.get("opacity", 1.0))
            pulse = el.get("pulse")
            if pulse:
                alpha *= 1 - float(pulse.get("amount", 0.15)) * (0.5 + 0.5 * math.sin(t * float(pulse.get("speed", 1.5)) * 2 * math.pi))
            cr.save()
            cr.new_path()
            try:
                getattr(self, "_el_" + el.get("type", ""), lambda *a: None)(cr, el, values, t, alpha, i)
            finally:
                cr.restore()
        cr.restore()
        for path in [p for p in self.clips if p not in self._used]:   # stop clips no longer shown
            self.clips.pop(path).close()

    def _el_text(self, cr, el, values, t, alpha, i):
        import cairo
        font = el.get("font", "sans-serif")
        if font.lower().endswith((".ttf", ".otf")):
            try:
                font = _load_font(self.theme.asset(font))
            except ThemeError:
                font = "sans-serif"
        weight = cairo.FONT_WEIGHT_BOLD if el.get("weight") == "bold" else cairo.FONT_WEIGHT_NORMAL
        cr.select_font_face(font, cairo.FONT_SLANT_NORMAL, weight)
        cr.set_font_size(float(el.get("size", 20)))
        s = self._format(str(el.get("text", "")), values)
        ext = cr.text_extents(s)
        spacing = float(el.get("letter_spacing", 0))
        width = ext.width + spacing * max(0, len(s) - 1)
        x, y = float(el.get("x", 0)), float(el.get("y", 0))
        align = el.get("align", "left")
        if align == "center":
            x -= width / 2 + ext.x_bearing
        elif align == "right":
            x -= width + ext.x_bearing
        r, g, b, a = self._color(el.get("color"), values.get(el.get("value")))
        cr.set_source_rgba(r, g, b, a * alpha)
        if spacing:
            cx = x
            for ch in s:                                   # cairo has no tracking: place letters one by one
                cr.move_to(cx, y)
                cr.show_text(ch)
                cx += cr.text_extents(ch).x_advance + spacing
        else:
            cr.move_to(x, y)
            cr.show_text(s)
        self.boxes[i] = (x + ext.x_bearing, y + ext.y_bearing, width, ext.height)

    def _paint_color(self, cr, spec, value, x0, x1, y, alpha):
        import cairo
        if isinstance(spec, dict):
            c0 = self._color(spec.get("from"), value)
            c1 = self._color(spec.get("to"), value)
            grad = cairo.LinearGradient(x0, y, x1, y)
            grad.add_color_stop_rgba(0, c0[0], c0[1], c0[2], c0[3] * alpha)
            grad.add_color_stop_rgba(1, c1[0], c1[1], c1[2], c1[3] * alpha)
            cr.set_source(grad)
            return c1
        c = self._color(spec, value, "accent")
        cr.set_source_rgba(c[0], c[1], c[2], c[3] * alpha)
        return c

    def _frac(self, el, v):
        lo, hi = float(el.get("min", 0)), float(el.get("max", 100))
        return 0.0 if v is None or hi == lo else max(0.0, min(1.0, (v - lo) / (hi - lo)))

    def _el_gauge(self, cr, el, values, t, alpha, i):
        import cairo
        cx, cy = float(el.get("x", 240)), float(el.get("y", 240))
        r, th = float(el.get("radius", 90)), float(el.get("thickness", 14))
        start = math.radians(float(el.get("start", 135)))
        sweep = math.radians(float(el.get("sweep", 270)))
        v = self._value(el.get("value"), values, el.get("smoothing"), f"g{i}")
        self.boxes[i] = (cx - r - th / 2, cy - r - th / 2, 2 * r + th, 2 * r + th)
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        cr.set_line_width(th)
        tr = self._color(el.get("track"), default="#ffffff14")
        cr.set_source_rgba(tr[0], tr[1], tr[2], tr[3] * alpha)
        cr.arc(cx, cy, r, start, start + sweep)
        cr.stroke()
        if el.get("show_value"):
            self._gauge_readout(cr, el, v, cx, cy, r, alpha)
        if v is None:
            return
        frac = self._frac(el, v)
        if frac <= 0:
            return
        col = self._paint_color(cr, el.get("color", "accent"), v, cx - r, cx + r, cy, alpha)
        cr.new_path()
        cr.arc(cx, cy, r, start, start + sweep * frac)
        cr.stroke()
        if el.get("glow", False):
            ang = start + sweep * frac
            tx, ty = cx + r * math.cos(ang), cy + r * math.sin(ang)
            tip = cairo.RadialGradient(tx, ty, 0, tx, ty, th * 1.6)
            tip.add_color_stop_rgba(0, col[0], col[1], col[2], (0.55 + 0.15 * math.sin(t * 3)) * alpha)
            tip.add_color_stop_rgba(1, col[0], col[1], col[2], 0)
            cr.set_source(tip)
            cr.new_path()
            cr.arc(tx, ty, th * 1.6, 0, 2 * math.pi)
            cr.fill()

    UNITS = {"cpu.temp": "°", "gpu.temp": "°", "cpu.load": "%", "gpu.load": "%", "ram.used": "%"}
    CAPTIONS = {"cpu.temp": "CPU", "gpu.temp": "GPU", "cpu.load": "CPU LOAD", "gpu.load": "GPU LOAD",
                "ram.used": "MEMORY"}

    def _gauge_readout(self, cr, el, v, cx, cy, r, alpha):
        """The number (and a small caption) in the middle of a gauge."""
        import cairo
        key = el.get("value")
        num = "--" if not isinstance(v, (int, float)) else f"{v:.0f}{self.UNITS.get(key, '')}"
        cap = el.get("label", self.CAPTIONS.get(key, ""))
        tc = self._color(el.get("text_color"), v, "#ffffff")
        cr.select_font_face("sans-serif", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        cr.set_font_size(r * 0.52)
        e = cr.text_extents(num)
        ny = cy + (e.height / 2 if not cap else e.height * 0.35)
        cr.set_source_rgba(tc[0], tc[1], tc[2], tc[3] * alpha)
        cr.move_to(cx - e.width / 2 - e.x_bearing, ny)
        cr.show_text(num)
        if cap:
            cr.select_font_face("sans-serif", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
            cr.set_font_size(r * 0.17)
            ce = cr.text_extents(cap)
            cr.set_source_rgba(tc[0], tc[1], tc[2], tc[3] * alpha * 0.65)
            cr.move_to(cx - ce.width / 2 - ce.x_bearing, ny + r * 0.32)
            cr.show_text(cap)
        cr.new_path()

    def _round_rect(self, cr, x, y, w, h):
        r = h / 2
        cr.new_path()
        cr.arc(x + w - r, y + r, r, -math.pi / 2, math.pi / 2)
        cr.arc(x + r, y + r, r, math.pi / 2, 3 * math.pi / 2)
        cr.close_path()

    def _el_bar(self, cr, el, values, t, alpha, i):
        x, y = float(el.get("x", 0)), float(el.get("y", 0))
        w, h = float(el.get("w", 200)), float(el.get("h", 10))
        self.boxes[i] = (x, y, w, h)
        tr = self._color(el.get("track"), default="#ffffff14")
        v = self._value(el.get("value"), values, el.get("smoothing"), f"b{i}")
        frac = self._frac(el, v)
        n = int(el.get("segments", 0))
        if n > 1:                                        # level-meter style: separate blocks
            gap = float(el.get("gap", 3))
            sw = (w - gap * (n - 1)) / n
            lo, hi = float(el.get("min", 0)), float(el.get("max", 100))
            for k in range(n):
                level = lo + (hi - lo) * (k + 1) / n    # the value this block stands for
                if k < round(frac * n):
                    spec = el.get("color", "accent")
                    if spec in ("temperature", "heat"):       # heat meter: each block shows its own temperature
                        rgb = temp_color(level) if spec == "temperature" else heat_mix(self._color("accent")[:3], level)
                        spec = "#%02x%02x%02x" % tuple(round(c * 255) for c in rgb)
                    for key in ("warn", "danger"):
                        if el.get(key) is not None and level > float(el[key]):
                            spec = el.get(f"{key}_color", "#ffb02e" if key == "warn" else "#ff4d4d")
                    c = self._color(spec if isinstance(spec, str) else "accent", v, "accent")
                else:
                    c = tr
                cr.set_source_rgba(c[0], c[1], c[2], c[3] * alpha)
                self._box(cr, x + k * (sw + gap), y, sw, h, float(el.get("corner", 2)))
                cr.fill()
            return
        cr.set_source_rgba(tr[0], tr[1], tr[2], tr[3] * alpha)
        self._round_rect(cr, x, y, w, h)
        cr.fill()
        if frac <= 0:
            return
        self._paint_color(cr, el.get("color", "accent"), v, x, x + w, y, alpha)
        self._round_rect(cr, x, y, max(w * frac, h), h)
        cr.fill()

    @staticmethod
    def _box(cr, x, y, w, h, r):
        r = max(0.0, min(r, w / 2, h / 2))
        cr.new_sub_path()
        cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
        cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
        cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
        cr.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
        cr.close_path()

    def _draw_image(self, cr, el, alpha=1.0):
        surf = self._image(el.get("src", ""))
        if surf is None:
            return
        x, y = float(el.get("x", 0)), float(el.get("y", 0))
        w, h = float(el.get("w", surf.get_width())), float(el.get("h", surf.get_height()))
        sw, sh = surf.get_width(), surf.get_height()
        k = (max if el.get("fit", "cover") == "cover" else min)(w / sw, h / sh)
        cr.save()
        cr.rectangle(x, y, w, h)
        cr.clip()
        cr.translate(x + (w - sw * k) / 2, y + (h - sh * k) / 2)
        cr.scale(k, k)
        cr.set_source_surface(surf, 0, 0)
        cr.paint_with_alpha(alpha)
        cr.restore()

    def _el_image(self, cr, el, values, t, alpha, i):
        self._draw_image(cr, el, alpha)
        self.boxes[i] = (float(el.get("x", 0)), float(el.get("y", 0)), float(el.get("w", 100)), float(el.get("h", 100)))

    def _el_circle(self, cr, el, values, t, alpha, i):
        cx, cy, r = float(el.get("x", 240)), float(el.get("y", 240)), float(el.get("radius", 50))
        self.boxes[i] = (cx - r, cy - r, 2 * r, 2 * r)
        c = self._color(el.get("color"), values.get(el.get("value")), "accent")
        cr.set_source_rgba(c[0], c[1], c[2], c[3] * alpha)
        spin = math.radians(float(el.get("spin", 0)) * t)    # degrees per second
        cr.arc(cx, cy, r, spin, spin + 2 * math.pi)
        if el.get("fill", True):
            cr.fill()
        else:
            cr.set_line_width(float(el.get("thickness", 4)))
            if el.get("dash"):                               # e.g. [2, 8]: dotted ring
                cr.set_dash([float(d) for d in el["dash"]])
                cr.set_line_cap(1)                           # round dots
            cr.stroke()


def save_theme(theme: Theme):
    """Write theme.json atomically (the engine hot-reloads it)."""
    path = os.path.join(theme.folder, "theme.json")
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(theme.data, f, indent=2)
    os.replace(tmp, path)


def _unique_id(base):
    taken = {t.id for t in list_themes()}
    i, cand = 1, base
    while cand in taken:
        i += 1
        cand = f"{base}-{i}"
    return cand


def duplicate_theme(theme: Theme, name=None):
    """Editable copy in the user folder (built-ins are never edited in place)."""
    name = name or f"{theme.name} copy"
    new_id = _unique_id(_safe_id(name))
    dest = os.path.join(USER, new_id)
    os.makedirs(USER, exist_ok=True)
    shutil.copytree(theme.folder, dest)
    t = Theme(dest)
    t.data.update(id=new_id, name=name, author="")
    save_theme(t)
    return Theme(dest)


def new_theme(name="My theme"):
    new_id = _unique_id(_safe_id(name))
    dest = os.path.join(USER, new_id)
    os.makedirs(os.path.join(dest, "assets"), exist_ok=True)
    data = {"format": FORMAT, "id": new_id, "name": name, "author": "", "version": "1.0", "size": 480,
            "background": {"color": "#09090d", "glow": {"color": "accent", "strength": 0.25, "speed": 0.25}},
            "elements": [{"type": "text", "text": "{time:%H:%M}", "x": 240, "y": 250, "size": 80,
                          "weight": "bold", "align": "center"}]}
    with open(os.path.join(dest, "theme.json"), "w") as f:
        json.dump(data, f, indent=2)
    return Theme(dest)


def export_theme(theme: Theme, path):
    """Zip the theme folder into a shareable .lxtheme package."""
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for root, _dirs, files in os.walk(theme.folder):
            for f in files:
                if f.endswith(".tmp"):
                    continue
                full = os.path.join(root, f)
                z.write(full, os.path.join(theme.id, os.path.relpath(full, theme.folder)))


def delete_theme(theme: Theme):
    if not theme.builtin:
        shutil.rmtree(theme.folder, ignore_errors=True)
