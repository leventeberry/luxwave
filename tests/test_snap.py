from luxwave.ui.snap import snap


def test_snaps_center_to_screen_center():
    (x, y), lines = snap((238, 100), (198, 80, 80, 40), [])
    assert x == 240 and ("v", 240) in lines


def test_snaps_edges_to_other_elements():
    other = (50, 300, 100, 20)                        # left edge at 50, top at 300
    (x, y), lines = snap((54, 297), (54, 297, 60, 20), [other])
    assert (x, y) == (50, 300)
    assert ("v", 50) in lines and ("h", 300) in lines


def test_mirror_position_across_center():
    cpu = (36, 174, 188, 188)                         # gauge centred at x=130
    (x, y), lines = snap((347, 268), (253, 174, 188, 188), [cpu])
    assert x == 350 and ("v", 350) in lines          # 480 - 130


def test_grid_when_nothing_is_close():
    (x, y), lines = snap((113, 77), (100, 60, 30, 30), [], grid=20, guides=False)
    assert (x, y) == (120, 80) and lines == []


def test_nothing_changes_when_off():
    assert snap((113, 77), (100, 60, 30, 30), [], grid=0, guides=False) == ((113, 77), [])


def test_screen_layouts():
    from luxwave.themes import screens
    sq = screens.get("lianli-galahad2")
    frame, (x, y, side) = screens.layout(sq, 1000, 600)
    assert frame[2] == frame[3] == side == 560 and x == 220
    rect = screens.get("msi-s360")
    frame, (x, y, side) = screens.layout(rect, 1000, 600)
    assert abs(frame[2] / frame[3] - 320 / 240) < 1e-9 and side == frame[3] and x > frame[0]
    assert screens.get("nope").id == screens.DEFAULT
    assert len({s.id for s in screens.SCREENS}) == len(screens.SCREENS)
