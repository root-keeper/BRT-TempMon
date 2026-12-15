"""Main application window coordinating Qt6 UI, system tray, and TelemetryWorker thread."""

from __future__ import annotations

import os
import time
from pathlib import Path

from tempmon import __app_name__, __version__
from tempmon.engine import TelemetryWorker
from tempmon.models import DiskSmartSnapshot, SystemSnapshot
from tempmon.qt_compat import QtCore, QtGui, QtWidgets, Signal, Slot
from tempmon.settings import TempMonSettings
from tempmon.ui.cards import (
    CpuCard,
    DisksCard,
    GpuCard,
    MemoryCard,
    format_smart_dialog_text,
)
from tempmon.ui.settings_dialog import SettingsDialog
from tempmon.ui.theme import PaletteTheme, build_stylesheet, resolve_theme
from tempmon.ui.tray import format_tray_lines, make_tray_icon


def autostart_desktop_path() -> Path:
    cfg_home = Path(os.environ.get("XDG_CONFIG_HOME") or (Path.home() / ".config"))
    return cfg_home / "autostart" / "tempmon.desktop"


def app_root_dir() -> Path:
    return Path(__file__).resolve().parent.parent.parent


class TempMonMainWindow(QtWidgets.QMainWindow):
    """Compact system monitor window with KDE theme tracking and Magpie backend."""

    _req_stop = Signal()
    _req_interval = Signal(int)
    _req_view_flags = Signal(bool, bool, bool)
    _req_smart = Signal(str)

    def __init__(self, start_minimized: bool = False) -> None:
        super().__init__()
        self.settings = TempMonSettings.load()
        self._theme: PaletteTheme = resolve_theme(self.settings.theme_mode)
        self._last_alert: dict[str, float] = {}
        self._last_snap: SystemSnapshot | None = None
        self._quitting = False
        self._gpu_cards: dict[str, GpuCard] = {}

        self._init_ui()
        self._init_tray()
        self._apply_theme()
        self._init_worker(start_minimized=start_minimized)

    def _init_ui(self) -> None:
        self.setWindowTitle(f"{__app_name__} v{__version__}")
        self.resize(470, 620)
        self.setMinimumWidth(400)

        root = QtWidgets.QWidget(self)
        root.setObjectName("root")
        self.setCentralWidget(root)
        outer = QtWidgets.QVBoxLayout(root)
        outer.setContentsMargins(14, 12, 14, 12)
        outer.setSpacing(8)

        # Header
        hdr = QtWidgets.QHBoxLayout()
        title_box = QtWidgets.QVBoxLayout()
        title_box.setSpacing(1)
        self.lbl_title = QtWidgets.QLabel(__app_name__)
        self.lbl_title.setObjectName("title")
        self.lbl_status = QtWidgets.QLabel("Подключение к Magpie...")
        self.lbl_status.setObjectName("sub")
        title_box.addWidget(self.lbl_title)
        title_box.addWidget(self.lbl_status)

        self.btn_settings = QtWidgets.QPushButton("Настройки")
        self.btn_settings.clicked.connect(self.open_settings)
        hdr.addLayout(title_box, 1)
        hdr.addWidget(self.btn_settings, 0)
        outer.addLayout(hdr)

        # Scrollable cards area
        scroll = QtWidgets.QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll_content = QtWidgets.QWidget()
        self.scroll_content.setObjectName("scrollContent")
        self.cards_layout = QtWidgets.QVBoxLayout(self.scroll_content)
        self.cards_layout.setContentsMargins(0, 0, 4, 0)
        self.cards_layout.setSpacing(9)

        self.cpu_card = CpuCard(expanded=self.settings.expanded_sections.get("cpu", False))
        self.cpu_card.toggled.connect(self._on_section_toggled)
        self.cards_layout.addWidget(self.cpu_card)

        self.gpu_container = QtWidgets.QVBoxLayout()
        self.gpu_container.setSpacing(9)
        self.cards_layout.addLayout(self.gpu_container)

        self.mem_card = MemoryCard(expanded=self.settings.expanded_sections.get("memory", False))
        self.mem_card.toggled.connect(self._on_section_toggled)
        self.cards_layout.addWidget(self.mem_card)

        self.disks_card = DisksCard(
            on_smart_request=self._on_smart_clicked,
            expanded=self.settings.expanded_sections.get("disks", False),
        )
        self.disks_card.toggled.connect(self._on_section_toggled)
        self.cards_layout.addWidget(self.disks_card)
        self.cards_layout.addStretch(1)

        scroll.setWidget(self.scroll_content)
        outer.addWidget(scroll, 1)

        # Bottom bar
        btns = QtWidgets.QHBoxLayout()
        self.btn_hide = QtWidgets.QPushButton("Свернуть в трей")
        self.btn_hide.clicked.connect(self.hide)
        self.btn_quit = QtWidgets.QPushButton("Выход")
        self.btn_quit.setObjectName("danger")
        self.btn_quit.clicked.connect(self.quit_app)
        btns.addWidget(self.btn_hide)
        btns.addStretch(1)
        btns.addWidget(self.btn_quit)
        outer.addLayout(btns)

        self._apply_card_visibility()

    def _init_tray(self) -> None:
        dpr = max(1.0, float(self.devicePixelRatioF()))
        icon = make_tray_icon(None, None, None, scale=dpr)
        self.setWindowIcon(icon)

        self.tray = QtWidgets.QSystemTrayIcon(icon, self)
        menu = QtWidgets.QMenu(self)

        self.act_cpu = QtGui.QAction("CPU: ...", self)
        self.act_cpu.setEnabled(False)
        self.act_gpu = QtGui.QAction("GPU: ...", self)
        self.act_gpu.setEnabled(False)
        self.act_ram = QtGui.QAction("RAM: ...", self)
        self.act_ram.setEnabled(False)
        self.act_disk = QtGui.QAction("Диски: ...", self)
        self.act_disk.setEnabled(False)

        act_open = QtGui.QAction("Открыть / Скрыть панель", self)
        act_open.triggered.connect(self.toggle_window)
        act_settings = QtGui.QAction("Настройки...", self)
        act_settings.triggered.connect(self.open_settings)
        act_quit = QtGui.QAction("Выход", self)
        act_quit.triggered.connect(self.quit_app)

        menu.addAction(self.act_cpu)
        menu.addAction(self.act_gpu)
        menu.addAction(self.act_ram)
        menu.addAction(self.act_disk)
        menu.addSeparator()
        menu.addAction(act_open)
        menu.addAction(act_settings)
        menu.addSeparator()
        menu.addAction(act_quit)

        self.tray.setContextMenu(menu)
        self.tray.activated.connect(self._on_tray_activated)
        self.tray.show()

    def _init_worker(self, start_minimized: bool) -> None:
        self._thread = QtCore.QThread(self)
        self._worker = TelemetryWorker(
            interval_ms=self.settings.update_interval_ms,
            slow_interval_ms=self.settings.slow_interval_ms,
            history_len=self.settings.history_length,
        )
        self._worker.moveToThread(self._thread)

        self._thread.started.connect(self._worker.start_worker)
        self._worker.snapshot_ready.connect(self._on_snapshot)
        self._worker.smart_ready.connect(self._on_smart_ready)

        self._req_stop.connect(self._worker.stop_worker)
        self._req_interval.connect(self._worker.set_interval_ms)
        self._req_view_flags.connect(self._worker.set_view_flags)
        self._req_smart.connect(self._worker.fetch_disk_smart)

        self._thread.start()
        self._sync_view_flags(visible=not start_minimized)

    def _apply_theme(self) -> None:
        self._theme = resolve_theme(self.settings.theme_mode)
        self.setStyleSheet(build_stylesheet(self._theme))
        if self._last_snap is not None:
            self._render_cards(self._last_snap)

    def _apply_card_visibility(self) -> None:
        self.cpu_card.setVisible(self.settings.show_cpu)
        for card in self._gpu_cards.values():
            card.setVisible(self.settings.show_gpu)
        self.mem_card.setVisible(self.settings.show_memory)
        self.disks_card.setVisible(self.settings.show_disks)
        self.btn_hide.setVisible(self.settings.close_to_tray)

    def _sync_view_flags(self, visible: bool | None = None) -> None:
        is_vis = self.isVisible() if visible is None else visible
        gpu_exp = any(c.is_expanded() for c in self._gpu_cards.values()) or self.settings.expanded_sections.get(
            "gpu", True
        )
        self._req_view_flags.emit(is_vis, gpu_exp, self.settings.show_gpu_processes)

    @Slot(str, bool)
    def _on_section_toggled(self, key: str, expanded: bool) -> None:
        store_key = "gpu" if key.startswith("gpu:") else key
        self.settings.expanded_sections[store_key] = expanded
        self.settings.save()
        self._sync_view_flags()
        if self._last_snap is not None and expanded:
            self._render_cards(self._last_snap)

    @Slot(str)
    def _on_smart_clicked(self, disk_id: str) -> None:
        self._req_smart.emit(disk_id)

    @Slot(str, object, str)
    def _on_smart_ready(
        self, disk_id: str, smart: DiskSmartSnapshot | None, error_msg: str
    ) -> None:
        if smart is None:
            QtWidgets.QMessageBox.information(
                self, f"SMART · {disk_id}", error_msg or "SMART-данные недоступны"
            )
            return
        QtWidgets.QMessageBox.information(
            self, f"SMART · {disk_id}", format_smart_dialog_text(smart)
        )

    def _ensure_gpu_cards(self, snap: SystemSnapshot) -> None:
        present = {g.gpu_id for g in snap.gpus}
        for stale in list(self._gpu_cards.keys()):
            if stale not in present:
                card = self._gpu_cards.pop(stale)
                self.gpu_container.removeWidget(card)
                card.deleteLater()

        default_exp = self.settings.expanded_sections.get("gpu", True)
        for g in snap.gpus:
            if g.gpu_id not in self._gpu_cards:
                card = GpuCard(g.gpu_id, expanded=default_exp)
                card.setVisible(self.settings.show_gpu)
                card.toggled.connect(self._on_section_toggled)
                self._gpu_cards[g.gpu_id] = card
                self.gpu_container.addWidget(card)

    def _render_cards(self, snap: SystemSnapshot) -> None:
        hist = self._worker.history
        if self.settings.show_cpu:
            self.cpu_card.update_data(
                snap.cpu,
                list(hist.cpu_usage),
                self.settings.show_sparklines,
                self._theme,
            )

        self._ensure_gpu_cards(snap)
        if self.settings.show_gpu:
            for g in snap.gpus:
                card = self._gpu_cards.get(g.gpu_id)
                if card is not None:
                    card.update_data(
                        g,
                        list(hist.gpu_usage.get(g.gpu_id, ())),
                        self.settings.show_sparklines,
                        self.settings.show_gpu_processes,
                        self._theme,
                    )

        if self.settings.show_memory:
            self.mem_card.update_data(
                snap.memory,
                list(hist.ram_pct),
                self.settings.show_sparklines,
                self._theme,
            )

        if self.settings.show_disks:
            self.disks_card.update_data(snap.disks, self._theme)

    def _can_alert(self, key: str) -> bool:
        now = time.time()
        if now - self._last_alert.get(key, 0.0) >= self.settings.alert_cooldown_s:
            self._last_alert[key] = now
            return True
        return False

    @Slot(object)
    def _on_snapshot(self, snap: SystemSnapshot) -> None:
        self._last_snap = snap

        if snap.magpie_error:
            self.lbl_status.setText(f"Magpie ошибка: {snap.magpie_error}")
            return

        pid_txt = f"pid {snap.magpie_pid}" if snap.magpie_pid else "offline"
        restarts_txt = f" · рестартов: {snap.magpie_restarts}" if snap.magpie_restarts else ""
        self.lbl_status.setText(f"Бэкенд: Magpie ({pid_txt}{restarts_txt})")

        # Update tray icon & tooltip (cheap even when hidden)
        primary_gpu_temp = snap.gpus[0].temp_c if snap.gpus else None
        dpr = max(1.0, float(self.devicePixelRatioF()))
        icon = make_tray_icon(snap.cpu.temp_c, primary_gpu_temp, snap.memory.used_pct, scale=dpr)
        self.tray.setIcon(icon)
        self.setWindowIcon(icon)

        cpu_line, gpu_line, ram_line, disk_line = format_tray_lines(snap)
        self.tray.setToolTip(
            f"CPU: {cpu_line}\nGPU: {gpu_line}\nRAM: {ram_line}\nДиск: {disk_line}"
        )
        self.act_cpu.setText(f"CPU: {cpu_line}")
        self.act_gpu.setText(f"GPU: {gpu_line}")
        self.act_ram.setText(f"RAM: {ram_line}")
        self.act_disk.setText(f"Диск: {disk_line}")

        if self.isVisible():
            self._render_cards(snap)

        if self.settings.alerts_enabled:
            if snap.cpu.temp_c is not None and snap.cpu.temp_c >= self.settings.cpu_crit_temp and self._can_alert("cpu"):
                self.tray.showMessage(
                    "CPU перегрев",
                    f"CPU: {snap.cpu.temp_c:.0f}°C",
                    QtWidgets.QSystemTrayIcon.MessageIcon.Warning,
                    5000,
                )
            if primary_gpu_temp is not None and primary_gpu_temp >= self.settings.gpu_crit_temp and self._can_alert("gpu"):
                self.tray.showMessage(
                    "GPU перегрев",
                    f"GPU: {primary_gpu_temp:.0f}°C",
                    QtWidgets.QSystemTrayIcon.MessageIcon.Warning,
                    5000,
                )
            if snap.memory.used_pct is not None and snap.memory.used_pct >= self.settings.ram_crit_pct and self._can_alert("ram"):
                self.tray.showMessage(
                    "RAM почти заполнена",
                    f"Использовано: {snap.memory.used_pct:.0f}%",
                    QtWidgets.QSystemTrayIcon.MessageIcon.Warning,
                    5000,
                )

    def _set_autostart(self, enabled: bool) -> None:
        target = autostart_desktop_path()
        try:
            if enabled:
                target.parent.mkdir(parents=True, exist_ok=True)
                launcher = app_root_dir() / "launch_linux.sh"
                icon_path = app_root_dir() / "assets" / "tempmon.svg"
                icon_val = str(icon_path) if icon_path.is_file() else "utilities-system-monitor"
                target.write_text(
                    "[Desktop Entry]\n"
                    "Type=Application\n"
                    "Name=BRT™ TempMon\n"
                    "Comment=Lightweight Magpie-based System Monitor\n"
                    f'Exec=/bin/bash "{launcher}" --minimized\n'
                    f"Icon={icon_val}\n"
                    "Terminal=false\n"
                    "Categories=System;Monitor;\n"
                    "X-KDE-autostart-after=panel\n",
                    encoding="utf-8",
                )
            elif target.exists():
                target.unlink()
        except OSError:
            pass

    def open_settings(self) -> None:
        dlg = SettingsDialog(
            self.settings,
            autostart_enabled=autostart_desktop_path().exists(),
            parent=self,
        )
        if dlg.exec() == QtWidgets.QDialog.DialogCode.Accepted:
            want_autostart = dlg.apply_to(self.settings)
            self.settings.save()
            self._set_autostart(want_autostart)
            self._req_interval.emit(self.settings.update_interval_ms)
            self._apply_card_visibility()
            self._apply_theme()
            self._sync_view_flags()
            if self._last_snap is not None:
                self._render_cards(self._last_snap)

    def _on_tray_activated(self, reason: QtWidgets.QSystemTrayIcon.ActivationReason) -> None:
        if reason in (
            QtWidgets.QSystemTrayIcon.ActivationReason.Trigger,
            QtWidgets.QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self.toggle_window()

    def toggle_window(self) -> None:
        if self.isVisible():
            self.hide()
        else:
            self.show()
            self.raise_()
            self.activateWindow()

    def showEvent(self, event: QtGui.QShowEvent) -> None:  # noqa: N802
        super().showEvent(event)
        self._sync_view_flags(visible=True)
        if self._last_snap is not None:
            self._render_cards(self._last_snap)

    def hideEvent(self, event: QtGui.QHideEvent) -> None:  # noqa: N802
        super().hideEvent(event)
        self._sync_view_flags(visible=False)

    def changeEvent(self, event: QtCore.QEvent) -> None:  # noqa: N802
        super().changeEvent(event)
        if event.type() == QtCore.QEvent.Type.ApplicationPaletteChange:
            if self.settings.theme_mode == "auto":
                self._apply_theme()

    def closeEvent(self, event: QtGui.QCloseEvent) -> None:  # noqa: N802
        if not self._quitting and self.settings.close_to_tray and self.tray.isVisible():
            event.ignore()
            self.hide()
            return
        self._shutdown_backend()
        event.accept()

    def _shutdown_backend(self) -> None:
        if self._quitting:
            return
        self._quitting = True
        self._req_stop.emit()
        self._thread.quit()
        self._thread.wait(4000)

    def quit_app(self) -> None:
        self._shutdown_backend()
        self.tray.hide()
        app = QtWidgets.QApplication.instance()
        if app is not None:
            app.quit()
