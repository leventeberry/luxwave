"""LuxWave engine: the one background process that talks to lighting hardware.

- Watches ~/.config/luxwave/state.json; when a device's look changes, applies it.
- Hardware effects are sent once (on a worker thread, so slow devices don't block others).
- Soft effects (devices that can only show one color) are animated here at ~30 frames/s.
- The window and the login service only edit state / send commands; they never touch hardware.
"""
import fcntl
import json
import os
import signal
import subprocess
import sys
import threading
import time
import traceback
from dataclasses import asdict

from .state import DIR, PATH, Store
from .worker import Worker

LOCK = os.path.join(DIR, "engine.lock")
CMD = os.path.join(DIR, "command.json")
STATUS = os.path.join(DIR, "status.json")
LOG = os.path.join(DIR, "engine.log")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FPS = 30


def _mtime(path):
    try:
        return os.stat(path).st_mtime_ns
    except OSError:
        return 0


def running():
    """True if an engine holds the lock."""
    os.makedirs(DIR, exist_ok=True)
    fd = os.open(LOCK, os.O_RDWR | os.O_CREAT, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        fcntl.flock(fd, fcntl.LOCK_UN)
        return False
    except BlockingIOError:
        return True
    finally:
        os.close(fd)


def ensure_running():
    if running():
        return False
    os.makedirs(DIR, exist_ok=True)
    log = open(LOG, "a")
    subprocess.Popen([sys.executable, "-m", "luxwave", "engine"], cwd=ROOT, stdout=log, stderr=log,
                     stdin=subprocess.DEVNULL, start_new_session=True)
    return True


def send_command(**kw):
    os.makedirs(DIR, exist_ok=True)
    tmp = CMD + ".tmp"
    with open(tmp, "w") as f:
        json.dump({"seq": time.time_ns(), **kw}, f)
    os.replace(tmp, CMD)


def read_status():
    try:
        with open(STATUS) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def cooling_devices(devices, data):
    """Devices whose fans/pump the engine drives. Experimental drivers only once their owner opted in."""
    ok = set(data.get("experimental_ok", []))
    return [d for d in devices if d.cooling and (d.status == "verified" or d.id in ok)]


class Engine:
    def __init__(self):
        os.makedirs(DIR, exist_ok=True)
        self.lock_fd = os.open(LOCK, os.O_RDWR | os.O_CREAT, 0o600)
        try:
            fcntl.flock(self.lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise SystemExit("LuxWave engine already running")
        self.stop = False
        self.lock = threading.Lock()
        self.native, self.bridged, self.bridge = [], [], None
        self.applied = {}      # device id -> what was last applied
        self.anim = {}         # device id -> (device, state) for soft effects
        self.hold = {}         # device id -> monotonic time until animation pauses (identify)
        self.errors = {}
        self.players = {}      # device id -> ScreenPlayer (LCD screens)
        self.dirty = True
        self.worker = Worker(self._result)

    # ----- devices -----
    @property
    def devices(self):
        return self.native + self.bridged

    def _scan_native(self):
        from .detect import scan
        old = {d.id: d for d in self.native}
        fresh = scan()[0]
        # keep existing objects (open file handles etc.) for devices that are still there
        self.native = [old.get(d.id, d) for d in fresh]
        for d in old.values():
            if d.id not in {x.id for x in self.native} and hasattr(d, "close"):
                d.close()
        self.applied = {k: v for k, v in self.applied.items() if k in {d.id for d in self.devices}}
        self.dirty = True

    def _load_bridge(self):
        from .detect import start_bridge
        try:
            self.bridge, bridged = start_bridge(self.native, spawn=True)
            with self.lock:
                self.bridged = bridged
                self.dirty = True
        except Exception as e:
            self.errors["openrgb"] = f"OpenRGB devices unavailable: {e}"
            self._write_status()

    # ----- applying -----
    def _result(self, device, err):
        changed = False
        if err:
            changed = self.errors.get(device.id) != err
            self.errors[device.id] = err
            self.applied.pop(device.id, None)     # try again on the next change
        elif device.id in self.errors:
            del self.errors[device.id]
            changed = True
        if changed:
            self._write_status()

    def _screen_error(self, device, err):
        if err:
            self.errors[device.id] = err
        else:
            self.errors.pop(device.id, None)
        self._write_status()

    def _sync(self):
        from .drivers.ga2lcd_screen import ScreenPlayer
        store = Store()
        for d in self.devices:
            store.load_options(d)
            if d.screen:
                if d.id not in self.players:
                    self.players[d.id] = ScreenPlayer(d, self._screen_error)
                cfg = store.screen(d.id)
                if cfg.get("mode") in ("theme", "stats") and not cfg.get("accent"):
                    cfg["accent"] = (store.data["global"].get("colors") or ["#a000ff"])[0]
                self.players[d.id].load(cfg)
                continue
            if not d.lighting:          # fans-only hub
                continue
            st = store.state_for(d.id)
            st.effect = d.pick_effect(st.effect)
            key = json.dumps([asdict(st), d.options], sort_keys=True)
            if self.applied.get(d.id) == key:
                continue
            self.applied[d.id] = key
            if st.effect in d.soft_effects:
                self.anim[d.id] = (d, st)
            else:
                self.anim.pop(d.id, None)
                self.worker.submit(d, lambda dev, st=st: dev.apply(st))

    def _identify(self, ids):
        for d in self.devices:
            if d.id not in ids or not d.lighting:
                continue
            self.hold[d.id] = time.monotonic() + 2.5

            def flash(dev):
                dev.identify()
                time.sleep(2)
                self.applied.pop(dev.id, None)    # re-apply the real look
                self.dirty = True
            self.worker.submit(d, flash)

    def _command(self):
        try:
            with open(CMD) as f:
                cmd = json.load(f)
        except (OSError, ValueError):
            return
        if cmd.get("identify"):
            self._identify(set(cmd["identify"]))
        if cmd.get("rescan"):
            self._scan_native()
        if cmd.get("reapply"):
            self.applied.clear()
            self.dirty = True

    def _write_status(self):
        from .sensors import HARDWARE
        data = {"pid": os.getpid(), "errors": self.errors, "animating": sorted(self.anim),
                "devices": [d.id for d in self.devices], "sensors": dict(HARDWARE),
                "cooling": dict(getattr(self, "duties", {}))}
        tmp = STATUS + ".tmp"
        with open(tmp, "w") as f:
            json.dump(data, f)
        os.replace(tmp, STATUS)

    # ----- main loop -----
    def run(self):
        for sig in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
            signal.signal(sig, lambda *_: setattr(self, "stop", True))
        self._scan_native()
        threading.Thread(target=self._load_bridge, daemon=True).start()
        threading.Thread(target=self._cooling_loop, daemon=True).start()
        seen_state, seen_cmd = _mtime(PATH), _mtime(CMD)
        print(f"engine started, pid {os.getpid()}", flush=True)
        while not self.stop:
            m = _mtime(PATH)
            if m != seen_state:
                seen_state, self.dirty = m, True
            m = _mtime(CMD)
            if m != seen_cmd:
                seen_cmd = m
                self._command()
            if self.dirty:
                self.dirty = False
                with self.lock:
                    self._sync()
                self._write_status()
            now = time.monotonic()
            for dev_id, (d, st) in list(self.anim.items()):
                if self.hold.get(dev_id, 0) > now:
                    continue
                try:
                    d.frame(st, now)
                    if dev_id in self.errors:
                        del self.errors[dev_id]
                        self._write_status()
                except Exception as e:
                    if self.errors.get(dev_id) != str(e):
                        self.errors[dev_id] = str(e)
                        traceback.print_exc()
                        self._write_status()
            time.sleep(1 / FPS if self.anim else 0.1)
        self.shutdown()

    # ----- fans & pump -----
    def _cooling_loop(self):
        """Once a second: read fan/pump sensors, work out each channel's speed, send what changed.
        The hardware keeps the last speed forever, so on any doubt a channel goes back to the motherboard."""
        from .cooling import Smoother, target
        from .sensors import HARDWARE, Stats
        from .themes import flat_values
        stats, smooth = Stats(), Smoother()
        self.duties, sent, last_send = {}, {}, {}
        self.touched = set()
        while not self.stop:
            time.sleep(1.0)
            data = Store().data
            cfg = data.get("cooling", {})
            active = cooling_devices(self.native, data)
            for d in [d for d in self.native if d.id in self.touched and d not in active]:
                self._release(d)                      # experimental control was just turned off
                for ch in d.cooling:
                    sent.pop(f"{d.id}/{ch}", None)
                    self.duties.pop(f"{d.id}/{ch}", None)
            for d in active:
                try:
                    HARDWARE.update(d.read_cooling())
                    self.errors.pop(f"{d.id}:cooling", None)
                except Exception as e:
                    self.errors[f"{d.id}:cooling"] = f"fan/pump reading: {e}"
            values = {**flat_values(stats.values), **HARDWARE}
            for d in active:
                self.touched.add(d.id)
                for ch, (_label, kind, _sensor) in d.cooling.items():
                    key = f"{d.id}/{ch}"
                    want = smooth(key, target(kind, cfg.get(d.id, {}).get(ch, {}), values))
                    stale = time.monotonic() - last_send.get(key, 0) > 10      # resend now and then (replug)
                    if key in sent and sent[key] == want and not stale:
                        continue
                    try:
                        d.set_cooling(ch, want)
                        sent[key], last_send[key] = want, time.monotonic()
                    except Exception as e:
                        self.errors[f"{key}:cooling"] = f"fan/pump control: {e}"
                    self.duties[key] = want
            self._write_status()
        stats.stop()

    def _release(self, d):
        for ch in d.cooling:
            try:
                d.set_cooling(ch, None)       # back to the motherboard
            except Exception:
                pass
        self.touched.discard(d.id)

    def _release_cooling(self):
        for d in [d for d in self.native if d.cooling]:
            if d.id in getattr(self, "touched", ()) or d.status == "verified":
                self._release(d)

    def shutdown(self):
        self._release_cooling()
        for p in self.players.values():
            p.halt()
        for d in self.native:
            if hasattr(d, "close"):
                d.close()
        if self.bridge:
            self.bridge.stop()
        try:
            os.remove(STATUS)
        except OSError:
            pass
        print("engine stopped", flush=True)


def main():
    Engine().run()
