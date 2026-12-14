import json

from luxwave.drivers.base import Setting, State
from luxwave.state import PATH, Store


def test_defaults_and_roundtrip(fresh_state):
    s = Store()
    assert s.state_for(None).effect == "rainbow"
    s.set_state(None, State(effect="static", colors=["#00ff00"]))
    s.set_label("dev", "My fans")
    s.save()
    again = Store()
    assert again.state_for(None).colors == ["#00ff00"]
    assert again.state_for("dev").colors == ["#00ff00"]        # devices follow All devices by default
    assert again.label("dev", "x") == "My fans"
    assert json.load(open(PATH))["global"]["effect"] == "static"


def test_custom_look_and_reset(fresh_state):
    s = Store()
    s.set_state("ring", State(effect="breathing", colors=["#0000ff"]))
    assert s.is_custom("ring") and not s.is_custom("other")
    assert s.state_for("ring").effect == "breathing"
    s.clear_custom("ring")
    assert not s.is_custom("ring")
    assert s.state_for("ring").effect == s.state_for(None).effect


def test_screen_and_options(fresh_state):
    s = Store()
    assert s.screen("scr") == {"source": "", "brightness": 100}
    s.set_screen("scr", mode="theme", theme="minimal")
    assert s.screen("scr")["theme"] == "minimal" and s.screen("scr")["brightness"] == 100

    class Dev:
        id = "hub"
        settings = [Setting("fans", "Fans", "int", 4)]
        options = {"fans": 4}
    d = Dev()
    s.set_option(d, "fans", 2)
    d2 = Dev()
    d2.options = {"fans": 4}
    s.load_options(d2)
    assert d2.options["fans"] == 2


def test_broken_file_falls_back_to_defaults(fresh_state, config_dir):
    open(PATH, "w").write("{not json")
    assert Store().state_for(None).effect == "rainbow"
