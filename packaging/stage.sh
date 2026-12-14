#!/bin/sh
# Install LuxWave into a staging root for a .deb/.rpm:  packaging/stage.sh <destdir>
#   /usr/lib/luxwave/      the app + its Python libraries (openrgb-python, hidapi, pyusb), private to LuxWave
#   /usr/bin/luxwave       launcher
#   desktop entry, icon, AppStream metainfo, udev rules
# GTK 4, libadwaita, PyGObject, pycairo and ffmpeg come from the distro (package dependencies).
set -eu
DEST=$1
ROOT=$(cd "$(dirname "$0")/.." && pwd)
LIB=/usr/lib/luxwave
python3 -m pip install --no-compile --disable-pip-version-check --root-user-action=ignore --break-system-packages \
  --target "$DEST$LIB" "$ROOT"
rm -rf "$DEST$LIB/bin" "$DEST$LIB"/*.dist-info/direct_url.json
install -d "$DEST/usr/bin"
cat > "$DEST/usr/bin/luxwave" <<'SH'
#!/bin/sh
# python -m runs from /usr/lib/luxwave so the app's private libraries are found (also by the engine it starts).
cd /usr/lib/luxwave && exec /usr/bin/python3 -m luxwave "$@"
SH
chmod 755 "$DEST/usr/bin/luxwave"
install -Dm644 "$ROOT/60-luxwave.rules" "$DEST/usr/lib/udev/rules.d/60-luxwave.rules"
install -Dm644 "$ROOT/data/io.github.leventeberry.Luxwave.desktop" "$DEST/usr/share/applications/io.github.leventeberry.Luxwave.desktop"
install -Dm644 "$ROOT/data/io.github.leventeberry.Luxwave.svg" "$DEST/usr/share/icons/hicolor/scalable/apps/io.github.leventeberry.Luxwave.svg"
install -Dm644 "$ROOT/data/io.github.leventeberry.Luxwave.metainfo.xml" "$DEST/usr/share/metainfo/io.github.leventeberry.Luxwave.metainfo.xml"
install -Dm644 "$ROOT/LICENSE" "$DEST/usr/share/licenses/luxwave/LICENSE"
