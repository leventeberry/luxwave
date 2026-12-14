#!/bin/sh
# Build a .deb on the distro it's for (Ubuntu/Debian):  packaging/deb/build.sh  -> dist/luxwave_<ver>_<distro>_amd64.deb
set -eu
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
VER=$(python3 -c "import re;print(re.search(r'^version = \"(.+)\"', open('$ROOT/pyproject.toml').read(), re.M).group(1))")
. /etc/os-release
PYV=$(python3 -c "import sys;print(f'{sys.version_info[0]}.{sys.version_info[1]}')")
PYN=$(python3 -c "import sys;print(f'{sys.version_info[0]}.{sys.version_info[1]+1}')")
STAGE=$(mktemp -d)
"$ROOT/packaging/stage.sh" "$STAGE"
install -d "$STAGE/DEBIAN"
cat > "$STAGE/DEBIAN/control" <<CTL
Package: luxwave
Version: $VER-1~$ID$VERSION_ID
Architecture: amd64
Maintainer: LuxWave <https://github.com/leventeberry/luxwave>
Depends: python3 (>= $PYV), python3 (<< $PYN), python3-gi, python3-gi-cairo, python3-cairo, gir1.2-gtk-4.0, gir1.2-adw-1, ffmpeg, libusb-1.0-0, fontconfig
Recommends: openrgb
Section: utils
Priority: optional
Homepage: https://github.com/leventeberry/luxwave
Description: RGB lighting and AIO screen control for Linux
 One app for fans, motherboard, AIO cooler, cables, RAM, keyboard and mouse
 lighting, fan and pump curves, and live themes for AIO cooler screens. Native
 drivers for hardware other Linux tools don't support yet, and everything
 OpenRGB supports through a built-in bridge.
CTL
cat > "$STAGE/DEBIAN/postinst" <<'POST'
#!/bin/sh
set -e
if [ "$1" = configure ]; then
  udevadm control --reload 2>/dev/null || true
  udevadm trigger --subsystem-match=hidraw --subsystem-match=usb 2>/dev/null || true
fi
POST
chmod 755 "$STAGE/DEBIAN/postinst"
mkdir -p "$ROOT/dist"
OUT="$ROOT/dist/luxwave_${VER}_${ID}${VERSION_ID}_amd64.deb"
dpkg-deb --root-owner-group --build "$STAGE" "$OUT"
echo "$OUT"
