"""python -m luxwave [engine|apply|detect]   (no argument: open the window)

engine  background process that owns the hardware and runs animations (started by the window)
apply   one-shot: apply the saved look and exit (no animations)
detect  list detected hardware
"""
import sys


def cli(cmd):
    from .detect import scan, start_bridge
    from .state import Store
    devices, unsupported, _board = scan()
    store, service = Store(), None
    try:
        service, bridged = start_bridge(devices)
        claimed = {d.vidpid for d in bridged}
        unsupported = [u for u in unsupported if u.usb.ids not in claimed]
        devices += bridged
    except Exception as e:
        print("OpenRGB bridge unavailable:", e, file=sys.stderr)
    for d in devices:
        store.load_options(d)
        if cmd == "detect":
            print(f"{d.status:12} {d.id:40} {d.name} — {d.vendor}")
        elif d.lighting:                # screens need the engine (continuous stream)
            try:
                d.apply(store.state_for(d.id))
                print("applied", d.id)
            except Exception as e:
                print("failed ", d.id, e, file=sys.stderr)
    if cmd == "detect":
        for u in unsupported:
            print(f"{'unsupported':12} {u.usb.ids:40} {u.usb.manufacturer} {u.usb.product} — {u.reason}")
    if service:
        service.stop()


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else "ui"
    if cmd == "engine":
        from .engine import main as engine_main
        return engine_main()
    if cmd in ("apply", "detect"):
        return cli(cmd)
    from .ui.window import run
    sys.exit(run())


if __name__ == "__main__":
    main()
