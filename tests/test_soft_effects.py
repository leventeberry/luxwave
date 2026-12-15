"""LuxWave's own lightning and starlight: dark between strikes, bright strikes, sparse twinkles."""
from luxwave import soft_effects as se
from luxwave.drivers import ga2lcd, slinf
from conftest import usb


def test_lightning_is_dark_sky_with_bright_strikes():
    samples = [se.lightning(t / 100, 4, 0.5)[0] for t in range(0, 3000)]       # 30 s, fastest
    peaks = [max(se.lightning(t / 100, 4, x / 10)[0] for x in range(11)) for t in range(0, 3000)]
    assert max(peaks) > 0.9                                                   # real, bright strikes
    dark = sum(1 for s in samples if s <= se.SKY + 0.01) / len(samples)
    assert dark > 0.6                                                         # mostly night sky, not a blink
    assert se.lightning(12.34, 2, 0.3) == se.lightning(12.34, 2, 0.3)        # app and engine agree


def test_starlight_twinkles_softly_and_sparsely():
    levels = [se.starlight(t / 30, 2, i)[0] for i in range(12) for t in range(0, 600)]
    assert max(levels) > 0.95 and sum(1 for v in levels if v > 0.5) / len(levels) < 0.35
    leds = se.frame("starlight", 5.0, 2, [(255, 0, 0), (0, 0, 255)], 30)
    assert len(leds) == 30 and all(max(c) <= 255 for c in leds)


def test_devices_without_them_pick_a_calm_look_not_rainbow():
    hub = slinf.SLInfinity(usb(0x0CF2, 0xA102))
    assert hub.pick_effect("starlight") == "breathing" and hub.pick_effect("lightning") == "breathing"
    ring = ga2lcd.GalahadLCD(usb(0x0416, 0x7395))
    assert ring.pick_effect("starlight") == "starlight"
