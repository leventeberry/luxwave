import shutil

import pytest

from luxwave.drivers import ga2lcd_screen as scr

SC = b"\x00\x00\x00\x01"
SPS, PPS = SC + b"\x67\x42\x00", SC + b"\x68\xce"
IDR, P1, P2 = SC + b"\x65\x88" + b"I" * 40, SC + b"\x41\x9a" + b"p" * 30, SC + b"\x41\x9a" + b"q" * 30
STREAM = SPS + PPS + IDR + P1 + P2


def test_settings_report():
    r = scr.settings_report(55)
    assert len(r) == 1024 and r[:2] == bytes([0x02, 0x0C])
    assert r[11:19] == bytes([0x04, 55, 0, 0, 0, 0, 0, 0x1E])


def test_frame_reports_chunk_and_reassemble():
    au = bytes(range(256)) * 10                       # 2560 bytes -> 3 chunks
    reps = list(scr.frame_reports(au))
    assert len(reps) == 3 and all(len(r) == 1024 for r in reps)
    out = b""
    for i, r in enumerate(reps):
        assert r[:2] == bytes([0x02, 0x0D])
        assert int.from_bytes(r[2:6], "big") == len(au) and int.from_bytes(r[6:9], "big") == i
        n = int.from_bytes(r[9:11], "big")
        out += r[11:11 + n]
    assert out == au


@pytest.mark.parametrize("step", [1, 7, 64, len(STREAM)])
def test_splitter_groups_frames_whatever_the_chunking(step):
    sp = scr.AUSplitter()
    aus = []
    for i in range(0, len(STREAM), step):
        aus += sp.feed(STREAM[i:i + step])
    aus += sp.feed(b"", final=True)
    assert aus == [SPS + PPS + IDR, P1, P2]


def test_splitter_keeps_multi_slice_frames_together():
    second_slice = SC + b"\x41\x20" + b"s" * 10        # first_mb_in_slice != 0: same frame
    sp = scr.AUSplitter()
    aus = sp.feed(SPS + PPS + IDR + second_slice + P1, final=True)
    assert aus == [SPS + PPS + IDR + second_slice, P1]


def test_media_mode_is_a_one_picture_theme(tmp_path):
    pic = tmp_path / "cat.png"
    pic.write_bytes(b"")
    th = scr._theme_for({"mode": "media", "source": str(pic)})
    el = th.data["elements"][0]
    assert el["type"] == "image" and el["w"] == el["h"] == scr.SIZE
    assert th.asset(el["src"]) == str(pic)


def test_screen_needs_ffmpeg(monkeypatch):
    from conftest import usb
    u = usb(0x0416, 0x7395)
    monkeypatch.setattr(shutil, "which", lambda n: None)
    assert not scr.GalahadScreen.match(u, {})
    monkeypatch.setattr(shutil, "which", lambda n: "/usr/bin/" + n)
    assert scr.GalahadScreen.match(u, {})


def test_player_ignores_logo_and_empty_media():
    p = scr.ScreenPlayer(object(), lambda d, e: None)
    p.load({"mode": "logo"})
    assert p.thread is None
    p.load({"mode": "media", "source": ""})
    assert p.thread is None
