"""Saved settings: ~/.config/luxwave/state.json"""
import json
import os
from dataclasses import asdict

from .drivers.base import State

DIR = os.path.join(os.environ.get("XDG_CONFIG_HOME", os.path.expanduser("~/.config")), "luxwave")
PATH = os.path.join(DIR, "state.json")

# one-time move from the working name's folder
_OLD = os.path.join(os.path.dirname(DIR), "prism")
if os.path.isdir(_OLD) and not os.path.exists(DIR):
    os.rename(_OLD, DIR)


class Store:
    def __init__(self):
        self.data = {"global": asdict(State()), "devices": {}}
        try:
            with open(PATH) as f:
                self.data.update(json.load(f))
        except (OSError, ValueError):
            pass
        if self.data.pop("sync", None) is not None:   # old model: per-device looks only when unsynced
            for d in self.data["devices"].values():
                d.pop("state", None)

    def save(self):
        os.makedirs(DIR, exist_ok=True)
        tmp = PATH + ".tmp"
        with open(tmp, "w") as f:
            json.dump(self.data, f, indent=2)
        os.replace(tmp, PATH)

    def _dev(self, dev_id):
        return self.data["devices"].setdefault(dev_id, {})

    # Every device follows the shared "All devices" look unless it has its own (custom) look.
    def state_for(self, dev_id):
        src = self.data["devices"].get(dev_id, {}).get("state") if dev_id else None
        return State(**(src or self.data["global"]))

    def is_custom(self, dev_id):
        return bool(self.data["devices"].get(dev_id, {}).get("state"))

    def set_state(self, dev_id, state):
        if dev_id is None:
            self.data["global"] = asdict(state)
        else:
            self._dev(dev_id)["state"] = asdict(state)

    def clear_custom(self, dev_id):
        self._dev(dev_id).pop("state", None)

    def label(self, dev_id, default):
        return self._dev(dev_id).get("label") or default

    def set_label(self, dev_id, text):
        self._dev(dev_id)["label"] = text

    def screen(self, dev_id):
        return dict({"source": "", "brightness": 100}, **self._dev(dev_id).get("screen", {}))

    def set_screen(self, dev_id, **kw):
        self._dev(dev_id).setdefault("screen", {}).update(kw)

    def load_options(self, device):
        device.options.update(self._dev(device.id).get("options", {}))

    def set_option(self, device, key, value):
        device.options[key] = value
        self._dev(device.id).setdefault("options", {})[key] = value
