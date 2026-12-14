import time

import pytest

from luxwave import sensors
from luxwave.drivers.base import EFFECTS


def test_stats_sample_has_sane_values():
    s = sensors.Stats()
    deadline = time.monotonic() + 3
    while s.values["ram"] == 0.0 and time.monotonic() < deadline:
        time.sleep(0.05)
    s.stop()
    v = s.values
    assert 0 < v["ram"] < 100 and 0 <= v["cpu_load"] <= 100
    assert v["cpu_temp"] is None or 0 < v["cpu_temp"] < 130


def test_effect_previews_draw_every_effect():
    cairo = pytest.importorskip("cairo")
    from luxwave.ui import preview
    surf = cairo.ImageSurface(cairo.FORMAT_RGB24, 120, 40)
    for e in EFFECTS:
        preview.draw(cairo.Context(surf), 120, 40, 1.5, e, [(255, 0, 0), (0, 0, 255)], 2, 80)


def test_version_is_consistent_and_has_release_notes():
    import os
    import re

    from luxwave import VERSION
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    assert f'version = "{VERSION}"' in open(os.path.join(root, "pyproject.toml")).read()
    assert re.search(rf"^## \[{re.escape(VERSION)}\]", open(os.path.join(root, "CHANGELOG.md")).read(), re.M)
