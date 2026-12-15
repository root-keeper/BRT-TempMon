#!/usr/bin/env bash
set -euo pipefail

DIR="$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")" && pwd)"
APP_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
ICON_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/icons/hicolor/scalable/apps"
AUTOSTART_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/autostart"

WITH_AUTOSTART=0
for arg in "$@"; do
    case "$arg" in
        --autostart) WITH_AUTOSTART=1 ;;
    esac
done

if [[ ! -x "$DIR/bin/tempmon-magpie" ]]; then
    echo "Ошибка: бинарник $DIR/bin/tempmon-magpie не найден. Запустите $DIR/scripts/build_magpie.sh" >&2
    exit 1
fi

mkdir -p "$APP_DIR" "$ICON_DIR"
chmod +x "$DIR/launch_linux.sh" "$DIR/tempmon_linux.py" "$DIR/uninstall_linux.sh"

cp -f "$DIR/assets/tempmon.svg" "$ICON_DIR/tempmon.svg"

cat > "$APP_DIR/tempmon.desktop" <<EOF
[Desktop Entry]
Type=Application
Version=1.0
Name=BRT™ TempMon
Comment=Мониторинг CPU / GPU / RAM / дисков на базе Magpie
Exec=/bin/bash "$DIR/launch_linux.sh"
Icon=tempmon
Terminal=false
Categories=System;Monitor;
StartupNotify=false
EOF

if [[ "$WITH_AUTOSTART" -eq 1 ]]; then
    mkdir -p "$AUTOSTART_DIR"
    cat > "$AUTOSTART_DIR/tempmon.desktop" <<EOF
[Desktop Entry]
Type=Application
Version=1.0
Name=BRT™ TempMon
Comment=Мониторинг CPU / GPU / RAM / дисков на базе Magpie
Exec=/bin/bash "$DIR/launch_linux.sh" --minimized
Icon=tempmon
Terminal=false
Categories=System;Monitor;
X-KDE-autostart-after=panel
EOF
fi

update-desktop-database "$APP_DIR" >/dev/null 2>&1 || true

echo "BRT™ TempMon установлен:"
echo "  - Меню приложений: $APP_DIR/tempmon.desktop"
echo "  - Иконка:          $ICON_DIR/tempmon.svg"
if [[ "$WITH_AUTOSTART" -eq 1 ]]; then
    echo "  - Автозапуск:      $AUTOSTART_DIR/tempmon.desktop"
fi
