#!/usr/bin/env bash
# Add LuxWave to the app launcher (per user, no root). Run from anywhere: tools/install-desktop.sh
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PY="$ROOT/.venv/bin/python"
[ -x "$PY" ] || PY="$(command -v python3)"
APPS="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
ICONS="${XDG_DATA_HOME:-$HOME/.local/share}/icons/hicolor/scalable/apps"
mkdir -p "$APPS" "$ICONS" "$APPS/icons"
cp "$ROOT/data/io.github.leventeberry.Luxwave.svg" "$ICONS/"
# Launchers that cache icon themes (e.g. Walker) need a direct file path; PNG works everywhere.
ICON="$APPS/icons/io.github.leventeberry.Luxwave.png"
if command -v rsvg-convert >/dev/null; then
  rsvg-convert -w 256 -h 256 "$ROOT/data/io.github.leventeberry.Luxwave.svg" -o "$ICON"
elif command -v magick >/dev/null; then
  magick -background none "$ROOT/data/io.github.leventeberry.Luxwave.svg" -resize 256x256 "$ICON"
else
  ICON="$ICONS/io.github.leventeberry.Luxwave.svg"
fi
cat > "$APPS/io.github.leventeberry.Luxwave.desktop" <<DESKTOP
[Desktop Entry]
Type=Application
Name=LuxWave
GenericName=RGB Lighting
Comment=Control your PC's RGB lighting
Exec=$PY -m luxwave
Path=$ROOT
Icon=$ICON
Terminal=false
Categories=Settings;HardwareSettings;
Keywords=rgb;lighting;led;fans;openrgb;lian li;
StartupWMClass=io.github.leventeberry.Luxwave
DESKTOP
command -v update-desktop-database >/dev/null && update-desktop-database "$APPS" || true
true  # user icon dir needs no cache
echo "Installed: $APPS/io.github.leventeberry.Luxwave.desktop"
