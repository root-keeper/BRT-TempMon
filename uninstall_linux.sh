#!/usr/bin/env bash
set -euo pipefail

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

pkill -f "tempmon_linux.py" 2>/dev/null || true
pkill -f "tempmon-magpie" 2>/dev/null || true

rm -f "$APP_DIR/tempmon.desktop" \
      "$AUTOSTART_DIR/tempmon.desktop" \
      "$ICON_DIR/tempmon.svg"

if [[ "$PURGE_CONFIG" -eq 1 ]]; then
    rm -rf "$CFG_DIR"
fi

update-desktop-database "$APP_DIR" >/dev/null 2>&1 || true

echo "Пользовательская интеграция BRT™ TempMon удалена."
if [[ "$PURGE_CONFIG" -eq 1 ]]; then
    echo "Конфигурация ($CFG_DIR) также удалена."
else
    echo "Конфигурация сохранена в $CFG_DIR (используйте --purge-config для удаления)."
fi
