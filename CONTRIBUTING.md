# Contributing to LuxWave

Thanks for helping! Quick guide:

1. Fork, make a branch, and open a pull request against `main`. Direct pushes to `main` are blocked.
2. Run the checks before you push:
   ```
   python -m venv --system-site-packages .venv && .venv/bin/pip install -r requirements.txt -r requirements-dev.txt
   .venv/bin/ruff check . && .venv/bin/python -m pytest
   ```
   Tests never touch real hardware; drivers are checked byte by byte against fakes.
3. New hardware: add a `Device` subclass in `luxwave/drivers/` (set `usb_id`, `name`, `vendor`, `effects`,
   and write `apply()`), list it in `luxwave/drivers/__init__.py`, and add a test in `tests/test_drivers.py`.
   Never send firmware-update commands, and never write to a device's flash/save area.
4. Add a line under **Unreleased** in `CHANGELOG.md` saying what changed, in plain words.
5. Screen themes are data only — please keep it that way (no scripts, no code in themes).

Contributions are licensed under GPL-3.0-or-later.
