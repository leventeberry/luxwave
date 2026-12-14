"""Galahad II LCD screen (480x480): stream H.264 video from Linux.

Protocol (docs/ga2-lcd.md, from L-Connect captures):
- HID report 0x02 (1024 bytes) on the AIO's hidraw node.
- `02 0c` + header + `04 <brightness %> 00 00 00 00 00 1e` = screen settings.
- `02 0d <frame len u32 BE> <chunk index u24 BE> <chunk len u16 BE> <up to 1013 bytes>` = one piece of
  one H.264 access unit (Annex-B). Baseline profile, 480x480, ~24 fps, keyframe every second.

Everything shown (themes, pictures, GIFs, videos) is drawn by the theme Renderer, piped through ffmpeg
and streamed: one pipeline for every mode.
"""
import os
import shutil
import subprocess
import threading
import time

from .base import Device, hex_to_rgb
from .ga2lcd import PID, VID, _hidraw

CHUNK = 1013
SIZE = 480
FPS = 24
X264 = ["-c:v", "libx264", "-profile:v", "baseline", "-level", "3.0", "-preset", "veryfast",
        "-tune", "zerolatency", "-bf", "0", "-g", str(FPS), "-x264-params", "sliced-threads=0:slices=1",
        "-b:v", "1500k", "-maxrate", "2000k", "-bufsize", "1000k", "-f", "h264", "-"]


def _report(cmd, total, index, payload):
    return (bytes([0x02, cmd]) + total.to_bytes(4, "big") + index.to_bytes(3, "big")
            + len(payload).to_bytes(2, "big") + payload).ljust(1024, b"\0")


def settings_report(brightness=100):
    payload = bytes([0x04, brightness, 0, 0, 0, 0, 0, 0x1E])
    return _report(0x0C, len(payload), 0, payload)


def frame_reports(au: bytes):
    for i in range(0, len(au), CHUNK):
        yield _report(0x0D, len(au), i // CHUNK, au[i:i + CHUNK])


class AUSplitter:
    """Annex-B byte stream in, finished access units (one per displayed frame) out.
    SPS/PPS/SEI ride with the next slice; a slice starts a new frame only if first_mb_in_slice == 0."""

    def __init__(self):
        self.buf, self.au, self.has_slice = b"", b"", False

    def feed(self, data, final=False):
        self.buf += data
        starts, i = [], 0
        while (i := self.buf.find(b"\x00\x00\x01", i)) >= 0:
            starts.append(i - 1 if i > 0 and self.buf[i - 1] == 0 else i)
            i += 3
        if final:
            starts.append(len(self.buf))
        out = []
        for a, b in zip(starts, starts[1:]):          # every NAL except the last is complete
            nal = self.buf[a:b]
            hdr = nal.find(b"\x00\x00\x01") + 3
            kind = nal[hdr] & 0x1F
            first_slice = kind in (1, 5) and len(nal) > hdr + 1 and nal[hdr + 1] & 0x80
            if self.has_slice and (kind in (7, 8, 6, 9) or first_slice):
                out.append(self.au)
                self.au, self.has_slice = b"", False
            self.au += nal
            self.has_slice |= kind in (1, 5)
        if starts:
            self.buf = self.buf[starts[-1]:]
        if final and self.au:
            out.append(self.au)
            self.au, self.has_slice = b"", False
        return out


class GalahadScreen(Device):
    """The 480x480 LCD on the Galahad II LCD pump. Not a light: shows themes, images, GIFs, video."""
    driver = "ga2screen"
    usb_id = (VID, PID)
    name = "AIO screen"
    vendor = "Lian Li Galahad II LCD"
    description = "480 × 480 screen on the pump"
    icon = "video-display-symbolic"
    status = "verified"
    lighting = False
    screen = True
    effects = []

    @classmethod
    def match(cls, usb, board):
        return super().match(usb, board) and shutil.which("ffmpeg") is not None

    def apply(self, state):
        pass  # screens are driven by ScreenPlayer in the engine


def _theme_for(cfg):
    """The Theme to draw for a screen config (a live theme, or one picture/GIF/video filling the screen)."""
    from ..themes import DEFAULT_ID, Theme, get_theme
    if cfg.get("mode") == "media":
        src = cfg["source"]
        return Theme(os.path.dirname(src), data={"format": 1, "elements": [
            {"type": "image", "src": os.path.basename(src), "x": 0, "y": 0, "w": SIZE, "h": SIZE, "fit": "cover"}]})
    return get_theme(cfg.get("theme") or DEFAULT_ID)


class ScreenPlayer:
    """Engine-side: keeps a video stream going to one screen (the screen needs a continuous stream)."""

    def __init__(self, device, on_error):
        self.device = device
        self.on_error = on_error
        self.cfg = None
        self.stop_flag = threading.Event()
        self.thread = None

    def load(self, cfg):
        if cfg == self.cfg:
            return
        self.cfg = dict(cfg)
        self.halt()
        mode = cfg.get("mode") or ("media" if cfg.get("source") else "logo")
        if mode == "logo" or (mode == "media" and not cfg.get("source")):
            return                          # nothing to show: leave the screen's own default
        self.stop_flag = threading.Event()
        self.thread = threading.Thread(target=self._run, args=(dict(cfg, mode=mode), self.stop_flag), daemon=True)
        self.thread.start()

    def halt(self):
        self.stop_flag.set()
        if self.thread:
            self.thread.join(timeout=3)
            self.thread = None

    def _run(self, cfg, stop):
        """Draw frames -> ffmpeg (stdin) -> H.264 (stdout) -> screen."""
        import cairo
        from ..sensors import Stats
        from ..themes import Renderer, Theme, ThemeError, flat_values
        try:
            theme = _theme_for(cfg)
            fd = os.open(_hidraw(), os.O_RDWR)
        except (ThemeError, OSError, RuntimeError) as e:
            self.on_error(self.device, f"screen: {e}")
            return
        acc = tuple(c / 255 for c in hex_to_rgb(cfg.get("accent") or "#a000ff"))
        dash = Renderer(theme, acc, int(cfg.get("rotation", 0)))
        stats = Stats()
        proc = subprocess.Popen(
            ["ffmpeg", "-hide_banner", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgr0",
             "-s", f"{SIZE}x{SIZE}", "-r", str(FPS), "-i", "-", "-pix_fmt", "yuv420p", *X264],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        tjson = os.path.join(theme.folder, "theme.json") if cfg["mode"] == "theme" else None

        def producer():
            surf = cairo.ImageSurface(cairo.FORMAT_RGB24, SIZE, SIZE)
            t0, n, seen = time.monotonic(), 0, None
            try:
                while not stop.is_set():
                    if tjson and n % 6 == 0:            # ~4x a second: pick up live edits from the editor
                        try:
                            m = os.stat(tjson).st_mtime_ns
                            if seen is not None and m != seen:
                                dash.theme = Theme(theme.folder)
                                dash.images.clear()
                            seen = m
                        except (OSError, ThemeError):
                            pass
                    dash.draw(cairo.Context(surf), SIZE, flat_values(stats.values), time.monotonic())
                    surf.flush()
                    proc.stdin.write(bytes(surf.get_data()))
                    proc.stdin.flush()
                    n += 1
                    delay = t0 + n / FPS - time.monotonic()
                    if delay > 0:
                        time.sleep(delay)
                    elif delay < -1:                    # fell far behind (suspend): resync the clock
                        t0, n = time.monotonic(), 0
            except OSError:
                pass
            finally:
                dash.close()
                try:
                    proc.stdin.close()
                except OSError:
                    pass

        threading.Thread(target=producer, daemon=True).start()
        self.on_error(self.device, None)
        split = AUSplitter()
        try:
            os.write(fd, settings_report(int(cfg.get("brightness", 100))))
            while not stop.is_set():
                data = proc.stdout.read1(65536)
                if not data:
                    break
                for au in split.feed(data):
                    for rep in frame_reports(au):
                        os.write(fd, rep)
        except OSError as e:
            self.on_error(self.device, f"screen: {e}")
        finally:
            stop.set()
            stats.stop()
            proc.kill()
            proc.wait()
            os.close(fd)
