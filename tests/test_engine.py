import threading
import time

import pytest

from luxwave import engine as eng
from luxwave.drivers.base import Device, State
from luxwave.state import Store
from luxwave.worker import Worker


class Light(Device):
    driver = "fake"
    usb_id = (1, 2)
    effects = ["static", "breathing", "rainbow", "off"]
    soft_effects = ["breathing"]

    def __init__(self, ident="fake", fail=False):
        super().__init__()
        self._id, self.fail, self.applied, self.frames = ident, fail, [], 0
        self.done = threading.Event()

    @property
    def id(self):
        return self._id

    def apply(self, state):
        self.applied.append(state.effect)
        self.done.set()
        if self.fail:
            raise RuntimeError("unplugged")

    def frame(self, state, t):
        self.frames += 1


def test_worker_runs_newest_job_per_device():
    results, gate = [], threading.Event()
    w = Worker(lambda d, err: results.append((d.id, err)))
    a, b = Light("a"), Light("b")
    w.submit(a, lambda d: gate.wait(2))          # keep the worker busy
    for i in range(5):
        w.submit(b, lambda d, i=i: d.applied.append(i))
    gate.set()
    deadline = time.monotonic() + 2
    while len(results) < 2 and time.monotonic() < deadline:
        time.sleep(0.01)
    assert b.applied == [4]                      # older jobs for b were replaced
    w.submit(a, lambda d: 1 / 0)
    deadline = time.monotonic() + 2
    while len(results) < 3 and time.monotonic() < deadline:
        time.sleep(0.01)
    assert results[-1][0] == "a" and "division" in results[-1][1]


@pytest.fixture
def engine(fresh_state):
    e = eng.Engine()
    yield e
    import fcntl
    import os
    fcntl.flock(e.lock_fd, fcntl.LOCK_UN)
    os.close(e.lock_fd)


def test_single_instance_lock(engine):
    assert eng.running()
    with pytest.raises(SystemExit):
        eng.Engine()


def test_sync_applies_changes_once_and_animates_soft_effects(engine):
    hw, soft = Light("hw"), Light("soft")
    engine.native = [hw, soft]
    store = Store()
    store.set_state(None, State(effect="static"))
    store.set_state("soft", State(effect="breathing"))
    store.save()
    engine._sync()
    assert hw.done.wait(2) and hw.applied == ["static"]
    assert "soft" in engine.anim and soft.applied == []
    hw.done.clear()
    engine._sync()                               # nothing changed: nothing re-sent
    assert not hw.done.wait(0.3)
    store.set_state(None, State(effect="meteor"))  # unsupported -> device's fallback
    store.save()
    engine._sync()
    assert hw.done.wait(2) and hw.applied[-1] == "rainbow"


def test_errors_are_reported_and_retried(engine):
    bad = Light("bad", fail=True)
    engine.native = [bad]
    engine._sync()
    deadline = time.monotonic() + 2
    while "bad" not in engine.errors and time.monotonic() < deadline:
        time.sleep(0.01)
    assert engine.errors["bad"] == "unplugged"
    assert "bad" not in engine.applied           # next change tries again
    engine._write_status()
    assert eng.read_status()["errors"] == {"bad": "unplugged"}


def test_commands(engine):
    d = Light("x")
    engine.native = [d]
    engine.applied["x"] = "old"
    eng.send_command(reapply=True)
    engine._command()
    assert engine.applied == {} and engine.dirty
