"""Galahad II LCD screen (480x480): stream H.264 video from Linux.

Protocol (docs/ga2-lcd.md, from L-Connect captures):
- HID report 0x02 (1024 bytes) on the AIO's hidraw node.
- `02 0c` + header + `04 <brightness %> 00 00 00 00 00 1e` = screen settings.
- `02 0d <frame len u32 BE> <chunk index u24 BE> <chunk len u16 BE> <up to 1013 bytes>` = one piece of
  one H.264 access unit (Annex-B). Baseline profile, 480x480, ~24 fps, keyframe every second.
"""
import os
import subprocess
import time

CHUNK = 1013
SIZE = 480


def settings_report(brightness=100):
    payload = bytes([0x04, brightness, 0, 0, 0, 0, 0, 0x1E])
    msg = (bytes([0x02, 0x0C]) + len(payload).to_bytes(4, "big") + (0).to_bytes(3, "big")
           + len(payload).to_bytes(2, "big") + payload)
    return msg.ljust(1024, b"\0")


def frame_reports(au: bytes):
    for i in range(0, len(au), CHUNK):
        piece = au[i:i + CHUNK]
        yield (bytes([0x02, 0x0D]) + len(au).to_bytes(4, "big") + (i // CHUNK).to_bytes(3, "big")
               + len(piece).to_bytes(2, "big") + piece).ljust(1024, b"\0")


def _nals(stream: bytes):
    """Split an Annex-B byte stream into NAL units (each returned with its start code)."""
    starts = []
    i = 0
    while True:
        i = stream.find(b"\x00\x00\x01", i)
        if i < 0:
            break
        s = i - 1 if i > 0 and stream[i - 1] == 0 else i
        starts.append((s, i + 3))
        i += 3
    for k, (s, body) in enumerate(starts):
        end = starts[k + 1][0] if k + 1 < len(starts) else len(stream)
        yield stream[s:end], stream[body] & 0x1F


def access_units(stream: bytes):
    """Group NAL units into access units (one per displayed frame): SPS/PPS/SEI ride with the next slice."""
    au, has_slice = b"", False
    for nal, kind in _nals(stream):
        hdr = nal.find(b"\x00\x00\x01") + 3
        # a slice starts a new frame only if first_mb_in_slice == 0 (ue(v) "1" bit = MSB set)
        first_slice = kind in (1, 5) and len(nal) > hdr + 1 and nal[hdr + 1] & 0x80
        starts_new = has_slice and (kind in (7, 8, 6, 9) or first_slice)
        if starts_new:
            yield au
            au, has_slice = b"", False
        au += nal
        if kind in (1, 5):
            has_slice = True
    if au:
        yield au


class AUSplitter:
    """Incremental version of access_units() for a live encoder: feed bytes, get finished frames."""

    def __init__(self):
        self.buf = b""
        self.au = b""
        self.has_slice = False

    def feed(self, data):
        self.buf += data
        out = []
        starts = []
        i = 0
        while True:
            i = self.buf.find(b"\x00\x00\x01", i)
            if i < 0:
                break
            starts.append(i - 1 if i > 0 and self.buf[i - 1] == 0 else i)
            i += 3
        if len(starts) < 2:
            return out
        for a, b in zip(starts, starts[1:]):          # every NAL except the last is complete
            nal = self.buf[a:b]
            hdr = nal.find(b"\x00\x00\x01") + 3
            kind = nal[hdr] & 0x1F
            first_slice = kind in (1, 5) and len(nal) > hdr + 1 and nal[hdr + 1] & 0x80
            if self.has_slice and (kind in (7, 8, 6, 9) or first_slice):
                out.append(self.au)
                self.au, self.has_slice = b"", False
            self.au += nal
            if kind in (1, 5):
                self.has_slice = True
        self.buf = self.buf[starts[-1]:]
        return out


X264 = ["-c:v", "libx264", "-profile:v", "baseline", "-level", "3.0", "-preset", "veryfast",
        "-tune", "zerolatency", "-bf", "0", "-x264-params", "sliced-threads=0:slices=1",
        "-b:v", "1500k", "-maxrate", "2000k", "-bufsize", "1000k", "-f", "h264", "-"]


def encode(inputs, seconds=None, fps=24, loop=True):
    """Run ffmpeg -> list of access units. inputs: ffmpeg input args (file or lavfi)."""
    vf = (f"scale={SIZE}:{SIZE}:force_original_aspect_ratio=increase,crop={SIZE}:{SIZE},"
          f"fps={fps},format=yuv420p")
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", *inputs]
    if seconds:
        cmd += ["-t", str(seconds)]
    cmd += ["-vf", vf, "-c:v", "libx264", "-profile:v", "baseline", "-level", "3.0",
            "-preset", "veryfast", "-tune", "zerolatency", "-g", str(fps), "-bf", "0",
            "-x264-params", "sliced-threads=0:slices=1", "-b:v", "1500k", "-maxrate", "2000k", "-bufsize", "1000k",
            "-f", "h264", "-"]
    out = subprocess.run(cmd, capture_output=True, check=True, timeout=180).stdout   # never hang the engine
    return list(access_units(out))


def stream(fd, aus, fps=24, seconds=None, loop=True, brightness=100):
    """Send access units in real time. Loops (the first unit is a keyframe, so looping is clean)."""
    os.write(fd, settings_report(brightness))
    period = 1 / fps
    t0 = time.monotonic()
    n = 0
    while True:
        for au in aus:
            for rep in frame_reports(au):
                os.write(fd, rep)
            n += 1
            delay = t0 + n * period - time.monotonic()
            if delay > 0:
                time.sleep(delay)
            if seconds and time.monotonic() - t0 >= seconds:
                return n
        if not loop:
            return n


# ---------------------------------------------------------------- device + player
import json  # noqa: E402
import shutil  # noqa: E402
import threading  # noqa: E402

from .base import Device  # noqa: E402

VID, PID = 0x0416, 0x7395
MAX_SECONDS = 60
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}


def _duration(path):
    try:
        out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                              "-of", "json", path], capture_output=True, text=True, timeout=20).stdout
        return float(json.loads(out)["format"]["duration"])
    except (ValueError, KeyError, OSError, subprocess.TimeoutExpired):
        return 0.0


def encode_file(path):
    ext = os.path.splitext(path)[1].lower()
    if ext in IMAGE_EXT:
        return encode(["-loop", "1", "-i", path], seconds=2)          # still image: 2 s loop
    secs = min(_duration(path) or MAX_SECONDS, MAX_SECONDS)
    return encode(["-i", path], seconds=max(secs, 1))                # GIF / video, plays in a loop


class GalahadScreen(Device):
    """The 480x480 LCD on the Galahad II LCD pump. Not a light: shows images, GIFs, video."""
    driver = "ga2screen"
    icon = "video-display-symbolic"
    status = "verified"
    lighting = False
    effects = []

    @classmethod
    def match(cls, usb, board):
        return usb.vid == VID and usb.pid == PID and shutil.which("ffmpeg") is not None

    @property
    def name(self):
        return "AIO screen"

    @property
    def vendor(self):
        return "Lian Li Galahad II LCD"

    def describe(self):
        return "480 × 480 screen on the pump"

    def apply(self, state):
        pass  # screens are driven by ScreenPlayer in the engine


class ScreenPlayer:
    """Engine-side: keeps a video stream going to one screen (the screen needs a continuous stream)."""

    def __init__(self, device, on_error):
        self.device = device
        self.on_error = on_error
        self.cfg = None
        self.aus = None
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
        target = self._run_live if mode in ("theme", "stats") else self._run
        self.thread = threading.Thread(target=target, args=(dict(cfg), self.stop_flag), daemon=True)
        self.thread.start()

    def halt(self):
        self.stop_flag.set()
        if self.thread:
            self.thread.join(timeout=3)
            self.thread = None

    def _run(self, cfg, stop):
        from .ga2lcd import _hidraw
        try:
            aus = encode_file(cfg["source"])
            if not aus:
                raise RuntimeError("could not decode that file")
            fd = os.open(_hidraw(), os.O_RDWR)
        except Exception as e:
            self.on_error(self.device, f"screen: {e}")
            return
        self.on_error(self.device, None)
        try:
            os.write(fd, settings_report(int(cfg.get("brightness", 100))))
            period = 1 / 24
            t0, n = time.monotonic(), 0
            while not stop.is_set():
                for au in aus:
                    if stop.is_set():
                        break
                    for rep in frame_reports(au):
                        os.write(fd, rep)
                    n += 1
                    delay = t0 + n * period - time.monotonic()
                    if delay > 0:
                        time.sleep(delay)
                    elif delay < -1:            # fell far behind (suspend, unplug): resync clock
                        t0, n = time.monotonic(), 0
        except OSError as e:
            self.on_error(self.device, f"screen: {e}")
        finally:
            os.close(fd)

    def _run_live(self, cfg, stop):
        """Live dashboard: draw frames -> ffmpeg (stdin) -> H.264 (stdout) -> screen."""
        import cairo
        from ..sensors import Stats
        from ..themes import DEFAULT_ID, Renderer, ThemeError, flat_values, get_theme
        from .base import hex_to_rgb
        from .ga2lcd import _hidraw
        fps = 24
        try:
            fd = os.open(_hidraw(), os.O_RDWR)
        except Exception as e:
            self.on_error(self.device, f"screen: {e}")
            return
        acc = tuple(c / 255 for c in hex_to_rgb(cfg.get("accent") or "#a000ff"))
        try:
            theme = get_theme(cfg.get("theme") or DEFAULT_ID)
        except ThemeError as e:
            os.close(fd)
            self.on_error(self.device, f"screen theme: {e}")
            return
        dash = Renderer(theme, acc, int(cfg.get("rotation", 0)))
        stats = Stats()
        proc = subprocess.Popen(
            ["ffmpeg", "-hide_banner", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgr0",
             "-s", f"{SIZE}x{SIZE}", "-r", str(fps), "-i", "-", "-g", str(fps), "-pix_fmt", "yuv420p", *X264],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)

        def producer():
            surf = cairo.ImageSurface(cairo.FORMAT_RGB24, SIZE, SIZE)
            t0, n = time.monotonic(), 0
            tjson = os.path.join(theme.folder, "theme.json")
            seen = os.stat(tjson).st_mtime_ns if os.path.exists(tjson) else 0
            try:
                while not stop.is_set():
                    if n % 6 == 0:                          # ~4x a second: pick up live edits from the editor
                        try:
                            m = os.stat(tjson).st_mtime_ns
                            if m != seen:
                                seen = m
                                dash.theme = type(theme)(theme.folder)
                                dash.images.clear()
                        except (OSError, ThemeError):
                            pass
                    dash.draw(cairo.Context(surf), SIZE, flat_values(stats.values), time.monotonic())
                    surf.flush()
                    proc.stdin.write(bytes(surf.get_data()))
                    proc.stdin.flush()
                    n += 1
                    delay = t0 + n / fps - time.monotonic()
                    if delay > 0:
                        time.sleep(delay)
                    elif delay < -1:
                        t0, n = time.monotonic(), 0
            except (BrokenPipeError, OSError):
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
