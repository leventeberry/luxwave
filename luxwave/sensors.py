"""Live system stats for screen themes, collected without root.

Sensors are found by name, so this works across machines:
- CPU temp: hwmon k10temp (AMD, Tctl) or coretemp (Intel, Package) or zenpower; CPU load from /proc/stat.
- GPU: NVIDIA via nvidia-smi; otherwise AMD dGPU via hwmon "amdgpu" + gpu_busy_percent.
- RAM from /proc/meminfo.
"""
import glob
import os
import shutil
import subprocess
import threading


def _read(path, default=None):
    try:
        with open(path) as f:
            return f.read().strip()
    except OSError:
        return default


def _hwmon(names):
    for h in glob.glob("/sys/class/hwmon/hwmon*"):
        if _read(f"{h}/name") in names:
            yield h


def _cpu_temp_path():
    prefer = {"k10temp": ["Tctl", "Tdie"], "zenpower": ["Tdie", "Tctl"], "coretemp": ["Package id 0"]}
    for h in _hwmon(prefer):
        name = _read(f"{h}/name")
        for want in prefer[name]:
            for lab in glob.glob(f"{h}/temp*_label"):
                if _read(lab) == want:
                    return lab.replace("_label", "_input")
        if os.path.exists(f"{h}/temp1_input"):
            return f"{h}/temp1_input"
    return None


def _amd_gpu():
    """(temp_path, busy_path, name) for an AMD GPU that isn't the CPU's tiny iGPU, if any."""
    for h in _hwmon({"amdgpu"}):
        dev = os.path.realpath(f"{h}/device")
        busy = f"{dev}/gpu_busy_percent"
        vram = int(_read(f"{dev}/mem_info_vram_total", "0") or 0)
        if vram >= 2 << 30:            # >= 2 GiB dedicated VRAM: a real graphics card
            return f"{h}/temp1_input", busy, "Radeon GPU"
    return None


HARDWARE = {}          # fan/pump RPM, coolant temperature … (filled by the engine's cooling loop)


def hardware():
    """Hardware readings: live in the engine process, from the engine's status file anywhere else."""
    if HARDWARE:
        return dict(HARDWARE)
    from .engine import read_status
    return read_status().get("sensors", {})


class Stats:
    """Samples once a second on its own thread; .values is always ready to read."""

    def __init__(self):
        self.values = {"cpu_temp": None, "cpu_load": 0.0, "gpu_temp": None, "gpu_load": None,
                       "ram": 0.0, "gpu_name": "", "cpu_freq": None}
        self._cpu_temp = _cpu_temp_path()
        self._nvidia = shutil.which("nvidia-smi")
        self._amd = None if self._nvidia else _amd_gpu()
        self._last = None
        self._stop = threading.Event()
        threading.Thread(target=self._loop, daemon=True).start()

    def stop(self):
        self._stop.set()

    def _loop(self):
        while not self._stop.is_set():
            try:
                self._sample()
            except Exception:
                pass
            self._stop.wait(1.0)

    def _sample(self):
        v = dict(self.values)
        v["hw"] = hardware()
        if self._cpu_temp:
            v["cpu_temp"] = int(_read(self._cpu_temp, "0")) / 1000
        freqs = [int(x) for x in (_read(p) for p in glob.glob("/sys/devices/system/cpu/cpu[0-9]*/cpufreq/scaling_cur_freq"))
                 if x and x.isdigit()]
        if freqs:
            v["cpu_freq"] = max(freqs) / 1e6                    # GHz, fastest core (what boost clocks show)
        with open("/proc/stat") as f:
            parts = [int(x) for x in f.readline().split()[1:]]
        idle, total = parts[3] + parts[4], sum(parts)
        if self._last:
            di, dt = idle - self._last[0], total - self._last[1]
            v["cpu_load"] = 100 * (1 - di / dt) if dt else 0
        self._last = (idle, total)
        mem = {}
        with open("/proc/meminfo") as f:
            for line in f:
                k, val = line.split(":")
                mem[k] = int(val.split()[0])
        v["ram"] = 100 * (1 - mem["MemAvailable"] / mem["MemTotal"])
        if self._nvidia:
            try:
                out = subprocess.run([self._nvidia, "--query-gpu=name,temperature.gpu,utilization.gpu",
                                      "--format=csv,noheader,nounits"],
                                     capture_output=True, text=True, timeout=3).stdout.splitlines()[0]
                name, temp, load = [x.strip() for x in out.split(",")]
                v.update(gpu_name=name.replace("NVIDIA GeForce ", ""), gpu_temp=float(temp), gpu_load=float(load))
            except (OSError, IndexError, ValueError, subprocess.TimeoutExpired):
                pass
        elif self._amd:
            tp, bp, name = self._amd
            v.update(gpu_name=name, gpu_temp=int(_read(tp, "0")) / 1000, gpu_load=float(_read(bp, "0") or 0))
        self.values = v
