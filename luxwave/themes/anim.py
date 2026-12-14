"""Looping GIF / video playback for screen themes.

Each animated asset gets one ffmpeg process that decodes it in real time (looping forever) into
premultiplied BGRA frames; the renderer just grabs the newest frame. Memory stays at one frame per
asset no matter how long the clip is.
"""
import json
import subprocess
import threading

ANIMATED = (".gif", ".mp4", ".webm", ".mov", ".mkv", ".m4v")
MAX_SIDE = 480        # the screen is 480x480; never decode bigger than that
FPS = 24


def is_animated(path):
    return path.lower().endswith(ANIMATED)


def _probe(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                          "stream=width,height", "-of", "json", path],
                         capture_output=True, text=True, timeout=10, stdin=subprocess.DEVNULL)
    s = json.loads(out.stdout)["streams"][0]
    return int(s["width"]), int(s["height"])


class Clip:
    """A looping clip; .surface() returns the latest frame as a cairo surface (or None)."""

    def __init__(self, path):
        self.path = path
        self.proc = None
        self.frame = None
        self.lock = threading.Lock()
        self.dead = False
        try:
            w, h = _probe(path)
        except Exception:
            self.dead = True
            return
        k = min(1.0, MAX_SIDE / max(w, h))
        self.w, self.h = max(1, round(w * k)), max(1, round(h * k))
        self.proc = subprocess.Popen(
            ["ffmpeg", "-nostdin", "-v", "error", "-re", "-stream_loop", "-1", "-i", path,
             "-an", "-vf", f"fps={FPS},scale={self.w}:{self.h},format=bgra,premultiply=inplace=1",
             "-f", "rawvideo", "-pix_fmt", "bgra", "-"],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL)
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        size = self.w * self.h * 4
        f = self.proc.stdout
        while True:
            buf = f.read(size)
            if not buf or len(buf) < size:
                break
            with self.lock:
                self.frame = buf
        self.dead = True

    def surface(self):
        import cairo
        with self.lock:
            buf = self.frame
        if buf is None:
            return None
        return cairo.ImageSurface.create_for_data(bytearray(buf), cairo.FORMAT_ARGB32,
                                                  self.w, self.h, self.w * 4)

    def close(self):
        if self.proc and self.proc.poll() is None:
            self.proc.kill()
            try:
                self.proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                pass
