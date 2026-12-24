#!/usr/bin/env bash
set -euo pipefail

message() {
    case "${LC_ALL:-${LC_MESSAGES:-${LANG:-C}}}" in
        ru|ru_*|ru.*|ru-*) printf '%s\n' "$2" ;;
        *) printf '%s\n' "$1" ;;
    esac
}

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
    message "Error: $DIR/bin/tempmon-magpie not found. Run $DIR/scripts/build_magpie.sh" "Ошибка: бинарник $DIR/bin/tempmon-magpie не найден. Запустите $DIR/scripts/build_magpie.sh" >&2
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
Comment=Lightweight hardware and temperature monitor (Magpie backend)
Comment[ru]=Мониторинг оборудования и температуры на базе Magpie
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
Comment=Lightweight hardware and temperature monitor (Magpie backend)
Comment[ru]=Мониторинг оборудования и температуры на базе Magpie
Exec=/bin/bash "$DIR/launch_linux.sh" --minimized
Icon=tempmon
Terminal=false
Categories=System;Monitor;
X-KDE-autostart-after=panel
EOF
fi

update-desktop-database "$APP_DIR" >/dev/null 2>&1 || true

message "BRT™ TempMon installed:" "BRT™ TempMon установлен:"
message "  - Applications menu: $APP_DIR/tempmon.desktop" "  - Меню приложений: $APP_DIR/tempmon.desktop"
message "  - Icon: $ICON_DIR/tempmon.svg" "  - Иконка:          $ICON_DIR/tempmon.svg"
if [[ "$WITH_AUTOSTART" -eq 1 ]]; then
    message "  - Autostart: $AUTOSTART_DIR/tempmon.desktop" "  - Автозапуск:      $AUTOSTART_DIR/tempmon.desktop"
fi
