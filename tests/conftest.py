"""Tests never touch real hardware or the real config: everything goes to a throwaway folder."""
import os
import sys
import tempfile

os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="luxwave-test-")   # before luxwave is imported
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest  # noqa: E402

from luxwave.detect import UsbDevice  # noqa: E402


def usb(vid, pid, **kw):
    return UsbDevice(vid, pid, kw.get("manufacturer", "Maker"), kw.get("product", "Thing"), "0100", "1-1")


@pytest.fixture
def config_dir():
    from luxwave.state import DIR
    os.makedirs(DIR, exist_ok=True)
    return DIR


@pytest.fixture
def fresh_state(config_dir):
    from luxwave.state import PATH
    if os.path.exists(PATH):
        os.remove(PATH)
    yield
    if os.path.exists(PATH):
        os.remove(PATH)
