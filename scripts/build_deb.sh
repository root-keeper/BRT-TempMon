#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/.." && pwd)"
PKG_NAME="tempmon"
VERSION="$(cd "$ROOT_DIR" && python3 -c 'from tempmon import __version__; print(__version__)')"
ARCH="$(dpkg --print-architecture)"
OUT_DEB="$ROOT_DIR/dist/${PKG_NAME}_${VERSION}_${ARCH}.deb"

if [[ ! -x "$ROOT_DIR/bin/tempmon-magpie" ]]; then
    echo "Error: $ROOT_DIR/bin/tempmon-magpie not built. Run scripts/build_magpie.sh first." >&2
    exit 1
fi

if [[ ! -s "$ROOT_DIR/share/hw.db" ]]; then
    echo "Error: $ROOT_DIR/share/hw.db not generated. Run scripts/build_magpie.sh first." >&2
    exit 1
fi

for tool in rsync dpkg-deb dpkg-shlibdeps; do
    if ! command -v "$tool" >/dev/null 2>&1; then
        echo "Error: required packaging tool '$tool' not found" >&2
        exit 1
    fi
done

# Detect versioned ELF dependencies in the same distribution that built Magpie.
mkdir -p "$ROOT_DIR/dist"
WORK="$(mktemp -d "$ROOT_DIR/dist/pkg.XXXXXXXX")"
trap 'rm -rf -- "$WORK"' EXIT
STAGE="$WORK/debian/tempmon"
mkdir "$WORK/debian"
printf 'Source: tempmon\nPackage: tempmon\nArchitecture: any\nDescription: TempMon\n' > "$WORK/debian/control"
# ctypes loads NNG at runtime. Forky also supports upgrades from libnng1.
NNG_DEP=libnng1
if [ "$(dpkg-query -W -f='${db:Status-Status}' libnng2 2>/dev/null || true)" = installed ]; then
    NNG_DEP="libnng2 | libnng1"
fi
mkdir -p \
    "$STAGE/DEBIAN" \
    "$STAGE/usr/bin" \
    "$STAGE/usr/lib/tempmon" \
    "$STAGE/usr/share/tempmon" \
    "$STAGE/usr/share/applications" \
    "$STAGE/usr/share/icons/hicolor/scalable/apps" \
    "$STAGE/usr/share/doc/tempmon"
chmod 0755 "$STAGE" "$STAGE/DEBIAN" "$STAGE/usr" "$STAGE/usr/bin" "$STAGE/usr/lib" "$STAGE/usr/lib/tempmon" "$STAGE/usr/share" "$STAGE/usr/share/tempmon" "$STAGE/usr/share/applications" "$STAGE/usr/share/icons" "$STAGE/usr/share/icons/hicolor" "$STAGE/usr/share/icons/hicolor/scalable" "$STAGE/usr/share/icons/hicolor/scalable/apps" "$STAGE/usr/share/doc" "$STAGE/usr/share/doc/tempmon"

# Copy Python package (excluding __pycache__)
rsync -a --chmod=F644 --exclude '__pycache__' --exclude '*.pyc' "$ROOT_DIR/tempmon" "$STAGE/usr/lib/tempmon/"
install -m 755 "$ROOT_DIR/tempmon_linux.py" "$STAGE/usr/lib/tempmon/tempmon_linux.py"
install -m 755 "$ROOT_DIR/bin/tempmon-magpie" "$STAGE/usr/lib/tempmon/tempmon-magpie"

install -m 644 "$ROOT_DIR/share/hw.db" "$STAGE/usr/share/tempmon/hw.db"

cat > "$STAGE/usr/bin/tempmon" <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
export PYTHONPATH="/usr/lib/tempmon${PYTHONPATH:+:$PYTHONPATH}"
export TEMPMON_MAGPIE_BIN="/usr/lib/tempmon/tempmon-magpie"
export MC_MAGPIE_HW_DB="/usr/share/tempmon/hw.db"
exec /usr/bin/python3 /usr/lib/tempmon/tempmon_linux.py "$@"
EOF
chmod 755 "$STAGE/usr/bin/tempmon"

install -m 644 "$ROOT_DIR/assets/tempmon.svg" "$STAGE/usr/share/icons/hicolor/scalable/apps/tempmon.svg"

install -m 644 "$ROOT_DIR/integration/tempmon.desktop" "$STAGE/usr/share/applications/tempmon.desktop"

install -m 644 "$ROOT_DIR/LICENSE" "$STAGE/usr/share/doc/tempmon/LICENSE"
install -m 644 "$ROOT_DIR/COPYRIGHT" "$STAGE/usr/share/doc/tempmon/COPYRIGHT"
install -m 644 "$ROOT_DIR/CHANGELOG.md" "$STAGE/usr/share/doc/tempmon/CHANGELOG.md"
install -m 644 "$ROOT_DIR/README.md" "$STAGE/usr/share/doc/tempmon/README.md"
install -m 644 "$ROOT_DIR/THIRD_PARTY_NOTICES.md" "$STAGE/usr/share/doc/tempmon/THIRD_PARTY_NOTICES.md"
install -m 644 "$ROOT_DIR/third_party/magpie/src/COPYING" "$STAGE/usr/share/doc/tempmon/LICENSE.Magpie"
python3 "$ROOT_DIR/scripts/component_notices.py"
DOC="$STAGE/usr/share/doc/tempmon"
install -d "$DOC/rust"
rust_docs="$(rustc --print sysroot)/share/doc/rust"
if [[ -f "$rust_docs/COPYRIGHT-library.html" ]]; then
    install -m 644 "$rust_docs/COPYRIGHT-library.html" "$DOC/rust/"
    install -d "$DOC/rust/licenses"
    install -m 644 "$rust_docs"/licenses/*.txt "$DOC/rust/licenses/"
else
    install -m 644 /usr/share/doc/libstd-rust-dev/copyright "$DOC/rust/COPYRIGHT"
fi
install -m 644 "$ROOT_DIR/share/COMPONENTS.txt" "$DOC/"
python3 "$ROOT_DIR/tests/check_notices.py" "$DOC"
install -m 644 "$ROOT_DIR/third_party/magpie/THIRD_PARTY_NOTICES.md" "$STAGE/usr/share/doc/tempmon/THIRD_PARTY_NOTICES.Magpie.md"
install -m 644 "$ROOT_DIR/third_party/magpie/src/platform-linux/hwdb/LICENSE.GPL2" "$STAGE/usr/share/doc/tempmon/LICENSE.hwdb.GPL2"
install -m 644 "$ROOT_DIR/third_party/magpie/src/platform-linux/hwdb/LICENSE.LGPL2.1" "$STAGE/usr/share/doc/tempmon/LICENSE.hwdb.LGPL2.1"

cat > "$STAGE/usr/share/doc/tempmon/copyright" <<'EOF'
Format: https://www.debian.org/doc/packaging-manuals/copyright-format/1.0/
Upstream-Name: BRT™ TempMon
Source: https://github.com/root-keeper/BRT-TempMon
Comment: Magpie backend source: https://gitlab.com/mission-center-devs/gng

Files: usr/bin/tempmon usr/lib/tempmon/tempmon_linux.py usr/lib/tempmon/tempmon/*.py
Copyright: 2026 ByReT (FqU)
License: GPL-3.0-or-later
 This program is free software: you can redistribute it and/or modify it
 under the terms of the GNU General Public License as published by the Free
 Software Foundation, either version 3 of the License, or (at your option)
 any later version.
 On Debian systems, the complete text of the GNU General Public License
 version 3 can be found in `/usr/share/common-licenses/GPL-3'.
Comment: Third-party components retain their original licenses and copyrights;
 see COMPONENTS.txt, THIRD_PARTY_NOTICES.md and the license files in this documentation
 directory.
EOF

SHLIBS="$(cd "$WORK" && dpkg-shlibdeps -O debian/tempmon/usr/lib/tempmon/tempmon-magpie)"
SHLIBS="${SHLIBS#shlibs:Depends=}"
test -n "$SHLIBS"
INSTALLED_KB=$(du -sk "$STAGE" | awk '{print $1}')

cat > "$STAGE/DEBIAN/control" <<EOF
Package: $PKG_NAME
Version: ${VERSION}-1
Section: utils
Priority: optional
Architecture: $ARCH
Installed-Size: $INSTALLED_KB
Depends: $SHLIBS, python3 (>= 3.11), python3-pyqt6, python3-protobuf, $NNG_DEP, libdrm2
Maintainer: ByReT (FqU) <root-keeper@users.noreply.github.com>
Homepage: https://github.com/root-keeper/BRT-TempMon
Description: Lightweight Qt6 hardware & temperature tray monitor powered by Magpie
 BRT™ TempMon monitors CPU, GPU (Intel Xe / AMD / NVIDIA), RAM/Swap/ZRAM,
 and physical disks in a compact KDE Plasma Wayland system tray and panel,
 using Mission Center's Magpie daemon as its primary telemetry backend.
EOF

chmod 0755 "$STAGE/DEBIAN"
find "$STAGE" -type d -exec chmod 0755 {} +
dpkg-deb --build --root-owner-group "$STAGE" "$OUT_DEB"
echo "Built Debian package: $OUT_DEB"
dpkg-deb --info "$OUT_DEB"
