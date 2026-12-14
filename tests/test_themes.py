import json
import os
import shutil
import time
import zipfile

import pytest

cairo = pytest.importorskip("cairo")
from luxwave import themes  # noqa: E402
from luxwave.themes import Renderer, Theme, ThemeError  # noqa: E402

VALUES = {"cpu.temp": 52.0, "cpu.load": 18.0, "gpu.temp": 41.0, "gpu.load": 7.0, "ram.used": 37.0,
          "gpu.name": "RTX 3050"}


def write_theme(folder, **data):
    os.makedirs(folder, exist_ok=True)
    data = {"format": 1, "name": "T", "elements": [], **data}
    with open(os.path.join(folder, "theme.json"), "w") as f:
        json.dump(data, f)
    return folder


def draw(theme, values=VALUES, size=480):
    surf = cairo.ImageSurface(cairo.FORMAT_RGB24, size, size)
    r = Renderer(theme)
    r.draw(cairo.Context(surf), size, values, time.monotonic())
    r.close()
    return r, surf


def test_builtins_load_and_draw():
    ids = {t.id for t in themes.list_themes()}
    assert {"aurora", "minimal"} <= ids
    for t in themes.list_themes():
        r, _ = draw(t)
        assert r.boxes, t.id
    assert themes.get_theme("nope").id == themes.DEFAULT_ID


def test_bad_themes_are_rejected(tmp_path):
    with pytest.raises(ThemeError):
        Theme(str(tmp_path))                                    # no theme.json
    with pytest.raises(ThemeError):
        Theme(write_theme(str(tmp_path / "a"), format=99))
    with pytest.raises(ThemeError):
        Theme(write_theme(str(tmp_path / "b"), elements="x"))


def test_assets_cannot_escape_the_theme(tmp_path):
    t = Theme(write_theme(str(tmp_path / "t")))
    assert t.asset("assets/x.png").endswith("assets/x.png")
    for bad in ("../secret", "/etc/passwd", "assets/../../x"):
        with pytest.raises(ThemeError):
            t.asset(bad)


def test_placeholders():
    r = Renderer(Theme("/", data={"format": 1, "elements": []}))
    assert r._format("{cpu.temp:.0f}° {gpu.name|upper}", VALUES) == "52° RTX 3050"
    assert r._format("{gpu.temp:.0f}", {}) == "--"
    assert r._format("{nonsense}", VALUES) == "--"
    assert len(r._format("{time:%H:%M}", {})) == 5


def test_temperature_colors():
    cold, hot = themes.temp_color(20), themes.temp_color(95)
    assert cold[2] > cold[0] and hot[0] > hot[2]
    assert themes.temp_color(None) == (0.5, 0.5, 0.55)


def test_every_element_type_draws(tmp_path):
    folder = write_theme(str(tmp_path / "all"), background={"color": "#102030", "glow": {"color": "accent"}},
                         elements=[
                             {"type": "text", "text": "{cpu.temp:.0f}°", "x": 10, "y": 40, "color": "temperature",
                              "value": "cpu.temp", "pulse": {"speed": 1}},
                             {"type": "gauge", "value": "cpu.temp", "x": 240, "y": 240, "show_value": True,
                              "color": {"from": "accent", "to": "temperature"}, "glow": True},
                             {"type": "bar", "value": "ram.used", "x": 20, "y": 400, "w": 200, "h": 10},
                             {"type": "circle", "x": 400, "y": 60, "radius": 20, "fill": False},
                             {"type": "image", "src": "assets/missing.png", "x": 0, "y": 0, "w": 50, "h": 50},
                             {"type": "text", "text": "hidden", "visible_if": "fan.rpm"},
                             {"type": "unknown-future-type"},
                         ])
    r, surf = draw(Theme(folder))
    assert set(r.boxes) == {0, 1, 2, 3, 4}               # hidden + unknown elements draw nothing
    assert surf.get_data()[0:3] != bytes(3)              # background painted


def test_gauge_shows_its_number():
    th = Theme("/", data={"format": 1, "elements": [
        {"type": "gauge", "value": "cpu.temp", "x": 240, "y": 240, "radius": 100, "show_value": True}]})
    _, with_num = draw(th)
    th.data["elements"][0]["show_value"] = False
    _, without = draw(th)
    centre = 240 * with_num.get_stride() + 240 * 4
    assert bytes(with_num.get_data())[centre - 4000:centre + 4000] != bytes(without.get_data())[centre - 4000:centre + 4000]


def test_rotation_moves_pixels():
    th = Theme("/", data={"format": 1, "background": {"color": "#000000"}, "elements": [
        {"type": "circle", "x": 60, "y": 60, "radius": 30, "color": "#ffffff"}]})
    surf = cairo.ImageSurface(cairo.FORMAT_RGB24, 480, 480)
    Renderer(th, rotation=180).draw(cairo.Context(surf), 480, {}, 0)
    px = lambda x, y: surf.get_data()[y * surf.get_stride() + x * 4]   # noqa: E731
    assert px(420, 420) == 255 and px(60, 60) == 0


def test_user_theme_lifecycle(tmp_path):
    t = themes.new_theme("Test Theme")
    assert not t.builtin and t.id.startswith("test-theme")
    t.data["elements"].append({"type": "circle"})
    themes.save_theme(t)
    assert len(Theme(t.folder).data["elements"]) == 2
    copy = themes.duplicate_theme(themes.get_theme("aurora"), "Aurora mine")
    assert copy.id == "aurora-mine" and not copy.builtin
    pkg = str(tmp_path / "t.lxtheme")
    themes.export_theme(t, pkg)
    themes.delete_theme(t)
    assert not os.path.exists(t.folder)
    back = themes.import_theme(pkg)
    assert back.id == t.id and len(back.data["elements"]) == 2
    for th in (back, copy):
        themes.delete_theme(th)
    themes.delete_theme(themes.get_theme("aurora"))      # built-ins are never deleted
    assert themes.get_theme("aurora").builtin


def test_import_rejects_path_traversal(tmp_path):
    pkg = tmp_path / "evil.lxtheme"
    with zipfile.ZipFile(pkg, "w") as z:
        z.writestr("theme.json", json.dumps({"format": 1, "elements": []}))
        z.writestr("../../escape.txt", "x")
    with pytest.raises(ThemeError):
        themes.import_theme(str(pkg))
    assert not (tmp_path.parent / "escape.txt").exists()


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")
def test_gif_and_video_animate(tmp_path):
    import subprocess
    folder = write_theme(str(tmp_path / "anim"), elements=[
        {"type": "image", "src": "assets/a.gif", "x": 0, "y": 0, "w": 100, "h": 100}])
    os.makedirs(folder + "/assets")
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=64x64:r=12:d=1",
                    "-t", "1", folder + "/assets/a.gif"], check=True, timeout=60)
    r = Renderer(Theme(folder))
    surf = cairo.ImageSurface(cairo.FORMAT_RGB24, 480, 480)
    frames = set()
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline and len(frames) < 3:
        r.draw(cairo.Context(surf), 480, {}, time.monotonic())
        frames.add(bytes(surf.get_data())[:100 * surf.get_stride()])
        time.sleep(0.1)
    assert len(r.clips) == 1 and len(frames) >= 3        # it really plays
    r.theme.data["elements"] = []
    r.draw(cairo.Context(surf), 480, {}, 0)
    assert not r.clips                                    # removed from the design -> decoder stopped
    r.close()


def test_new_builtins_use_their_bundled_fonts():
    from luxwave.themes import _load_font
    for tid in ("core", "telemetry", "stack"):
        t = themes.get_theme(tid)
        assert t.builtin and "accent" not in t.data           # follow the lighting color
        r, _ = draw(t)
        assert r.boxes, tid
    folder = themes.get_theme("core").folder
    assert _load_font(os.path.join(folder, "assets/SpaceGrotesk.ttf")) == "Space Grotesk"   # not a run-together name


def test_segments_dash_spacing_and_theme_accent():
    th = Theme("/", data={"format": 1, "accent": "#ff0000", "background": {"color": "#000000"}, "elements": [
        {"type": "bar", "value": "cpu.temp", "x": 0, "y": 0, "w": 480, "h": 20, "segments": 10, "gap": 4,
         "min": 0, "max": 100, "warn": 50, "danger": 80, "warn_color": "#ffff00", "danger_color": "#0000ff",
         "color": "accent", "smoothing": 0},
        {"type": "circle", "x": 240, "y": 300, "radius": 100, "fill": False, "dash": [2, 8], "spin": 30},
        {"type": "text", "text": "ABC", "x": 10, "y": 200, "size": 20, "letter_spacing": 10}]})
    r, surf = draw(th, values={"cpu.temp": 100.0})
    px = lambda x, y: tuple(surf.get_data()[y * surf.get_stride() + x * 4: y * surf.get_stride() + x * 4 + 3])  # noqa: E731
    assert px(20, 10) == (0, 0, 255)            # first block: theme accent red (BGR)
    assert px(250, 10) == (0, 255, 255)         # above warn: yellow
    assert px(450, 10) == (255, 0, 0)           # above danger: blue
    assert px(46, 10) == (0, 0, 0)              # gap between blocks
    plain = Renderer(Theme("/", data={"format": 1, "elements": [{"type": "text", "text": "ABC", "size": 20}]}))
    s2 = cairo.ImageSurface(cairo.FORMAT_RGB24, 480, 480)
    plain.draw(cairo.Context(s2), 480, {}, 0)
    assert r.boxes[2][2] > plain.boxes[0][2] + 15  # letter spacing widens the text


def test_heat_meter_blocks_follow_temperature():
    th = Theme("/", data={"format": 1, "background": {"color": "#000000"}, "elements": [
        {"type": "bar", "value": "cpu.temp", "x": 0, "y": 0, "w": 480, "h": 20, "segments": 4, "gap": 0,
         "min": 0, "max": 100, "color": "temperature", "smoothing": 0}]})
    _, surf = draw(th, values={"cpu.temp": 100.0})
    first = surf.get_data()[60 * 4: 60 * 4 + 3]       # block standing for 25°: cool (blue > red)
    last = surf.get_data()[420 * 4: 420 * 4 + 3]      # block standing for 100°: hot (red > blue)
    assert first[0] > first[2] and last[2] > last[0]


def test_heat_mode_keeps_lighting_color_until_hot():
    purple = (0.55, 0.0, 1.0)
    assert themes.heat_mix(purple, 45) == purple and themes.heat_mix(purple, None) == purple
    warm, hot = themes.heat_mix(purple, 75), themes.heat_mix(purple, 95)
    assert warm[0] > purple[0] and hot == themes.RED
