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
    assert re.search(rf"^Version:\s+{re.escape(VERSION)}$", open(os.path.join(root, "packaging/rpm/luxwave.spec")).read(), re.M)
    assert f'<release version="{VERSION}"' in open(os.path.join(root, "data/io.github.leventeberry.Luxwave.metainfo.xml")).read()
    for pkgbuild in ("packaging/aur/PKGBUILD", "packaging/arch/PKGBUILD"):
        assert f"pkgver={VERSION}" in open(os.path.join(root, pkgbuild)).read()


def test_every_effect_has_its_own_preview():
    """No two effects may share an identical preview (standard looks + Strimer presets)."""
    cairo = pytest.importorskip("cairo")
    from luxwave.ui import preview
    seen = {}
    for e in EFFECTS:
        if e == "off":
            continue
        frames = []
        for t in (0.9, 1.7, 2.6):
            surf = cairo.ImageSurface(cairo.FORMAT_RGB24, 120, 40)
            preview.draw(cairo.Context(surf), 120, 40, t, e, [(140, 0, 255), (0, 200, 255)], 2, 100)
            frames.append(bytes(surf.get_data()))
        key = b"".join(frames)
        assert key not in seen, f"{e} looks exactly like {seen.get(key)}"
        seen[key] = e
