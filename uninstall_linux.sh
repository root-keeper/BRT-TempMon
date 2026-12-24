#!/usr/bin/env bash
set -euo pipefail

message() {
    case "${LC_ALL:-${LC_MESSAGES:-${LANG:-C}}}" in
        ru|ru_*|ru.*|ru-*) printf '%s\n' "$2" ;;
        *) printf '%s\n' "$1" ;;
    esac
}

APP_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
ICON_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/icons/hicolor/scalable/apps"
AUTOSTART_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/autostart"
CFG_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/tempmon"

PURGE_CONFIG=0
for arg in "$@"; do
    case "$arg" in
        --purge-config) PURGE_CONFIG=1 ;;
    esac
done

message "Close your source copy of TempMon if it is running." "Закройте TempMon, запущенный из исходников, если он работает."

rm -f "$APP_DIR/tempmon.desktop" \
      "$AUTOSTART_DIR/tempmon.desktop" \
      "$ICON_DIR/tempmon.svg"

if [[ "$PURGE_CONFIG" -eq 1 ]]; then
    rm -rf "$CFG_DIR"
fi

update-desktop-database "$APP_DIR" >/dev/null 2>&1 || true

message "BRT™ TempMon user integration removed." "Пользовательская интеграция BRT™ TempMon удалена."
if [[ "$PURGE_CONFIG" -eq 1 ]]; then
    message "Settings in $CFG_DIR were also removed." "Конфигурация ($CFG_DIR) также удалена."
else
    message "Settings kept in $CFG_DIR (use --purge-config to remove them)." "Конфигурация сохранена в $CFG_DIR (используйте --purge-config для удаления)."
fi
