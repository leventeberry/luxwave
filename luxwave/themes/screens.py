"""AIO screens LuxWave knows about, for "Preview on…" in the theme editor.

Sizes come from the manufacturers' spec sheets (Dec 2026). shape: "square", "round" or "rect".
Themes are designed on a square canvas; on a rectangular screen the square is centred (black bars on
the sides), on a round screen the corners are cut off — the preview shows exactly that.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Screen:
    id: str
    name: str
    w: int
    h: int
    shape: str
    inches: float


SCREENS = [
    Screen("lianli-galahad2", "Lian Li Galahad II LCD / HydroShift LCD", 480, 480, "square", 2.88),
    Screen("lianli-hydroshift2c", "Lian Li HydroShift II LCD-C", 480, 480, "round", 2.1),
    Screen("corsair-link", "Corsair iCUE LINK LCD / Elite LCD", 480, 480, "round", 2.1),
    Screen("tt-toughliquid", "Thermaltake TOUGHLIQUID Ultra", 480, 480, "round", 2.1),
    Screen("nzxt-elite", "NZXT Kraken Elite", 640, 640, "round", 2.72),
    Screen("nzxt-z3", "NZXT Kraken Z53 / Z63 / Z73", 320, 320, "round", 2.36),
    Screen("nzxt-kraken", "NZXT Kraken / Kraken Plus", 240, 240, "square", 1.54),
    Screen("msi-s360", "MSI MEG CoreLiquid S360", 320, 240, "rect", 2.4),
]
DEFAULT = SCREENS[0].id
# Which preset matches a connected screen device (driver name -> screen id).
FOR_DRIVER = {"ga2screen": "lianli-galahad2"}


def get(screen_id):
    return next((s for s in SCREENS if s.id == screen_id), SCREENS[0])


def layout(screen, width, height, margin=20):
    """Fit a screen into a width x height area. Returns (frame, square): frame = (x, y, w, h) of the whole
    screen, square = (x, y, side) of the square design area inside it (centred)."""
    f = max(0.01, min((width - 2 * margin) / screen.w, (height - 2 * margin) / screen.h))
    fw, fh = screen.w * f, screen.h * f
    fx, fy = (width - fw) / 2, (height - fh) / 2
    side = min(fw, fh)
    return (fx, fy, fw, fh), (fx + (fw - side) / 2, fy + (fh - side) / 2, side)
