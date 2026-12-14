"""Snapping for the theme editor (no GTK here, so it's easy to test).

Smart guides line the moving element's left/center/right (and top/middle/bottom) up with the screen's
edges and center, with every other element, and with the mirror image of other elements across the
center (so a second gauge lands exactly opposite the first). If no guide is close, the grid takes over.
"""
THRESHOLD = 6          # design pixels


def _axis(lo, size, targets, threshold):
    """Best (adjustment, target) for one axis, or (None, None). targets: [(position, is_mirror)]."""
    best = (None, None)
    for p in (lo, lo + size / 2, lo + size):
        for t, mirror in targets:
            if mirror and p != lo + size / 2:
                continue                              # mirror positions only make sense for centers
            d = t - p
            if abs(d) <= threshold and (best[0] is None or abs(d) < abs(best[0])):
                best = (d, t)
    return best


def snap(anchor, box, others, design=480, grid=0, guides=True, threshold=THRESHOLD):
    """anchor: element (x, y) after the raw move. box: its (x, y, w, h) after the raw move.
    others: boxes of the other elements. Returns ((x, y), guide_lines) where guide_lines is a list
    of ("v", x) / ("h", y) to draw."""
    x, y = anchor
    lines = []
    for axis, (lo, size) in (("v", (box[0], box[2])), ("h", (box[1], box[3]))):
        i = 0 if axis == "v" else 1
        adj = None
        if guides:
            targets = [(0, False), (design / 2, False), (design, False)]
            for o in others:
                ol, osz = o[i], o[i + 2]
                targets += [(ol, False), (ol + osz / 2, False), (ol + osz, False)]
                if axis == "v":
                    targets.append((design - (ol + osz / 2), True))
            adj, t = _axis(lo, size, targets, threshold)
            if adj is not None:
                lines.append((axis, t))
        if adj is None and grid:
            pos = (x, y)[i]
            adj = round(pos / grid) * grid - pos
        if adj:
            if axis == "v":
                x += adj
            else:
                y += adj
    return (round(x), round(y)), lines
