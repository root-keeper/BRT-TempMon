"""Main application window coordinating Qt6 UI, system tray, and TelemetryWorker thread."""

from __future__ import annotations

import os
from copy import deepcopy
import time
from pathlib import Path

from tempmon.i18n import set_language, tr
from tempmon import __app_name__, __version__
from tempmon.engine import TelemetryWorker
from tempmon.models import DiskSmartSnapshot, SystemSnapshot
from tempmon.qt_compat import QtCore, QtGui, QtWidgets, Signal, Slot
from tempmon.settings import TempMonSettings, resolve_limits
from tempmon.ui.write_warnings import WriteDialog, message as write_message
from tempmon.ui.cards import (
    CpuCard,
    DisksCard,
    GpuCard,
    MemoryCard,
)
from tempmon.smart import Request, SmartCache
from tempmon.ui.smart import SmartDialog
from tempmon.ui.export import populate_menu
from tempmon.ui.settings_dialog import SettingsDialog
from tempmon.ui.theme import PaletteTheme, build_stylesheet, resolve_theme
from tempmon.ui.tray import format_tray_lines, gpu_label, make_tray_icon, tray_gpu


def autostart_desktop_path() -> Path:
    cfg_home = Path(os.environ.get("XDG_CONFIG_HOME") or (Path.home() / ".config"))
    return cfg_home / "autostart" / "tempmon.desktop"


def app_root_dir() -> Path:
    return Path(__file__).resolve().parent.parent.parent


class TempMonMainWindow(QtWidgets.QMainWindow):
    """Compact system monitor window with KDE theme tracking and Magpie backend."""

    _req_stop = Signal()
    _req_interval = Signal(int)
    _req_view_flags = Signal(bool, object, bool, bool)
    _req_writes = Signal(object, object)
    _req_smart = Signal(object)

    def __init__(self, start_minimized: bool = False) -> None:
        super().__init__()
        self.settings = TempMonSettings.load()
        set_language(self.settings.language, QtCore.QLocale.system().name())
        self._theme: PaletteTheme = resolve_theme(self.settings.theme_mode)
        self._write_overrides = {}
        self._write_sent = {}
        self._write_seen = {}
        self._write_after = float("-inf")
        self._last_alert: dict[str, float] = {}
        self._last_snap: SystemSnapshot | None = None
        self._last_good: SystemSnapshot | None = None
        self._last_good_at: float | None = None
        self._quitting = False
        self._gpu_cards: dict[str, GpuCard] = {}

        self.smart = SmartCache()
        self._smart_dialog = None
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
        self.lbl_status = QtWidgets.QLabel(tr("Connecting to Magpie..."))
        self.lbl_status.setObjectName("sub")
        title_box.addWidget(self.lbl_title)
        title_box.addWidget(self.lbl_status)

        self.btn_settings = QtWidgets.QPushButton(tr("Settings"))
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
            smart=self.smart,
            expanded=self.settings.expanded_sections.get("disks", False),
        )
        self.disks_card.writes_enabled = self.settings.write_mode != "off"
        self.disks_card.limits_requested.connect(self._drive_limits)
        self.disks_card.toggled.connect(self._on_section_toggled)
        self.cards_layout.addWidget(self.disks_card)
        self.cards_layout.addStretch(1)

        scroll.setWidget(self.scroll_content)
        outer.addWidget(scroll, 1)

        # Bottom bar
        btns = QtWidgets.QHBoxLayout()
        self.btn_hide = QtWidgets.QPushButton(tr("Minimize to tray"))
        self.btn_hide.clicked.connect(self.hide)
        self.btn_quit = QtWidgets.QPushButton(tr("Quit"))
        self.btn_quit.setObjectName("danger")
        self.btn_quit.clicked.connect(self.quit_app)
        btns.addWidget(self.btn_hide)
        btns.addStretch(1)
        btns.addWidget(self.btn_quit)
        outer.addLayout(btns)

        self._apply_card_visibility()

    def _init_tray(self) -> None:
        self.tray = QtWidgets.QSystemTrayIcon(self)
        menu = QtWidgets.QMenu(self)

        self.act_telemetry = QtGui.QAction(self)
        self.act_telemetry.setEnabled(False)
        menu.addAction(self.act_telemetry)
        self.act_cpu = QtGui.QAction(self)
        self.act_gpu = QtGui.QAction(self)
        self.act_ram = QtGui.QAction(self)
        self.act_disk = QtGui.QAction(self)
        self._reading_actions = (self.act_cpu, self.act_gpu, self.act_ram, self.act_disk)
        for action in self._reading_actions:
            action.setEnabled(False)
            menu.addAction(action)

        self.act_open = QtGui.QAction(tr("Show / hide window"), self)
        self.act_open.triggered.connect(self.toggle_window)
        self.act_settings = QtGui.QAction(tr("Settings..."), self)
        self.act_settings.triggered.connect(self.open_settings)
        self.act_quit = QtGui.QAction(tr("Quit"), self)
        self.act_quit.triggered.connect(self.quit_app)

        menu.addSeparator()
        menu.addAction(self.act_open)
        menu.addAction(self.act_settings)
        self.export_menu = menu.addMenu(tr("De-identified diagnostic export"))
        populate_menu(self)
        self.export_menu.aboutToShow.connect(lambda: populate_menu(self))
        menu.addSeparator()
        menu.addAction(self.act_quit)

        self.tray.setContextMenu(menu)
        self.tray.activated.connect(self._on_tray_activated)
        self._update_tray()
        self.tray.show()

    def _init_worker(self, start_minimized: bool) -> None:
        self._thread = QtCore.QThread(self)
        self._worker = TelemetryWorker(
            interval_ms=self.settings.update_interval_ms,
            slow_interval_ms=self.settings.slow_interval_ms,
            history_len=self.settings.history_length,
        )
        # start_worker polls immediately, before queued view updates can run.
        self._worker.set_view_flags(not start_minimized, *self._gpu_view_flags())
        self._worker.configure_writes(*self._write_config())
        self._worker.moveToThread(self._thread)

        self._thread.started.connect(self._worker.start_worker)
        # quit() is thread-safe. Cleanup must finish before the event loop stops,
        # even when the GUI is waiting for exit during session shutdown.
        self._worker.stopped.connect(self._thread.quit, QtCore.Qt.ConnectionType.DirectConnection)
        self._thread.finished.connect(self._worker.deleteLater)
        self._thread.finished.connect(self._finish_quit)
        QtWidgets.QApplication.instance().aboutToQuit.connect(self._wait_for_backend)
        self._worker.snapshot_ready.connect(self._on_snapshot)
        self._worker.smart_ready.connect(self._on_smart_ready)

        self._req_writes.connect(self._worker.configure_writes)
        self._req_stop.connect(self._worker.stop_worker)
        self._req_interval.connect(self._worker.set_interval_ms)
        self._req_view_flags.connect(self._worker.set_view_flags)
        self.disks_card.reset_requested.connect(self._worker.reset_statistics)
        self._req_smart.connect(self._worker.fetch_disk_smart)

        self._thread.start()

    def _apply_theme(self) -> None:
        self._theme = resolve_theme(self.settings.theme_mode)
        self.setStyleSheet(build_stylesheet(self._theme))
        if self._last_good is not None:
            self._render_cards(self._last_good)

    def _apply_card_visibility(self) -> None:
        self.cpu_card.setVisible(self.settings.show_cpu)
        for card in self._gpu_cards.values():
            card.setVisible(self.settings.show_gpu)
        self.mem_card.setVisible(self.settings.show_memory)
        self.disks_card.setVisible(self.settings.show_disks)
        self.btn_hide.setVisible(self.settings.close_to_tray)

    def _gpu_view_flags(self) -> tuple[dict[str, bool], bool, bool]:
        shown = self.settings.show_gpu
        cards = {gid: shown and card.is_expanded() for gid, card in self._gpu_cards.items()}
        return cards, shown and self.settings.expanded_sections.get("gpu", True), self.settings.show_gpu_processes

    def _sync_view_flags(self, visible: bool | None = None) -> None:
        is_vis = self.isVisible() if visible is None else visible
        self._req_view_flags.emit(is_vis, *self._gpu_view_flags())

    def _persist(self, candidate: TempMonSettings) -> bool:
        try:
            candidate.save()
        except (OSError, ValueError):
            QtWidgets.QMessageBox.warning(
                self, tr("Settings"), tr("Could not save settings. Previous settings are still active."))
            return False
        self.settings = candidate
        return True

    @Slot(str, bool)
    def _on_section_toggled(self, key: str, expanded: bool) -> None:
        store_key = "gpu" if key.startswith("gpu:") else key
        candidate = deepcopy(self.settings)
        candidate.expanded_sections[store_key] = expanded
        if not self._persist(candidate):
            for card in (self.cpu_card, self.mem_card, self.disks_card, *self._gpu_cards.values()):
                if card.key == key:
                    card.set_expanded(not expanded)
            return
        self._sync_view_flags()
        if self._last_good is not None and (expanded or key == "disks"):
            self._render_cards(self._last_good)

    @Slot(str)
    def _on_smart_clicked(self, disk_id: str) -> None:
        if disk_id in self.smart.last:
            self._show_smart(disk_id)
        else:
            self._request_smart(disk_id)

    def _request_smart(self, disk_id):
        request = self.smart.begin(disk_id)
        if request:
            self._req_smart.emit(request)

    @Slot(object, object, str)
    def _on_smart_ready(
        self, request: Request, smart: DiskSmartSnapshot | None, error_msg: str
    ) -> None:
        if self._quitting or not self.smart.accept(request, smart) or not self.isVisible():
            return
        disk_id = request.disk_id
        if disk_id not in self.smart.last:
            message = {
                "unavailable": tr("Magpie unavailable"),
                "no_data": tr("No SMART data for this drive"),
                "read_error": tr("Could not read SMART data"),
            }.get(error_msg, tr("SMART data unavailable"))
            QtWidgets.QMessageBox.information(self, f"SMART · {disk_id}", message)
            return
        self._show_smart(disk_id)

    def _show_smart(self, disk_id):
        if self._smart_dialog:
            self._smart_dialog.close()
        dialog = SmartDialog(self, self.smart.last[disk_id], disk_id in self.smart.failed)
        dialog.read.setEnabled(disk_id not in self.smart.uncertain)
        dialog.reread.connect(self._request_smart)
        self._smart_dialog = dialog
        dialog.finished.connect(self._smart_closed)
        dialog.open()

    def _smart_closed(self):
        self._smart_dialog = None

    def _ensure_gpu_cards(self, snap: SystemSnapshot) -> None:
        present = {g.gpu_id for g in snap.gpus}
        changed = present != self._gpu_cards.keys()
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
        if changed:
            self._sync_view_flags()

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
            self.disks_card.writes_enabled = self.settings.write_mode != "off"
            self.disks_card.update_data(snap.disks, self._theme)

    def _can_alert(self, key: str, now: float) -> bool:
        if key not in self._last_alert:
            self._last_alert[key] = now
            return True
        return False

    @Slot(object)
    def _on_snapshot(self, snap: SystemSnapshot) -> None:
        if self._quitting:
            return
        was_offline = self.disks_card.offline
        self.disks_card.offline = snap.magpie_error is not None
        self.smart.sync(snap.disks, self.disks_card.offline)
        if self._smart_dialog:
            data = self._smart_dialog.data
            if self.smart.last.get(data.disk_id) is not data:
                self._smart_dialog.close()
            else:
                self._smart_dialog.read.setEnabled(data.disk_id not in self.smart.uncertain)
                self._smart_dialog.refresh(data, data.disk_id in self.smart.failed)
        self._last_snap = snap
        self._update_status(snap)
        if snap.magpie_error is not None:
            if not was_offline and self.isVisible() and self.settings.show_disks and self._last_good:
                self.disks_card.update_data(self._last_good.disks, self._theme)
            self._update_tray()
            return

        self._last_good = snap
        self._last_good_at = time.monotonic()
        self._update_tray()
        if self.isVisible():
            self._render_cards(snap)
        self._check_alerts(snap)

    def _update_status(self, snap: SystemSnapshot) -> None:
        if snap.magpie_error is not None:
            missing = snap.magpie_error == "missing"
            self.lbl_status.setText(tr("Magpie not found") if missing else tr("Magpie unavailable"))
            self.lbl_status.setToolTip(
                tr("Build or install tempmon-magpie.") if missing
                else tr("Could not retrieve telemetry from Magpie.")
            )
            return

        self.lbl_status.setToolTip("")
        pid_txt = f"pid {snap.magpie_pid}" if snap.magpie_pid else tr("offline")
        restarts_txt = tr(" · restarts: {0}", snap.magpie_restarts) if snap.magpie_restarts else ""
        self.lbl_status.setText(tr("Backend: Magpie ({0}{1})", pid_txt, restarts_txt))

    def _update_tray(self) -> None:
        snap = self._last_good
        failed = self._last_snap is not None and self._last_snap.magpie_error is not None
        status = ""
        if self._last_good_at is None:
            status = tr("Magpie unavailable · No data") if failed else tr("No data")
        elif failed:
            age = int(time.monotonic() - self._last_good_at)
            status = tr("Connection lost · Stale data ({0} s ago)", age)

        self.act_telemetry.setText(status)
        self.act_telemetry.setVisible(bool(status))
        for action in self._reading_actions:
            action.setVisible(snap is not None)

        gpu = tray_gpu(snap) if snap else None
        icon = make_tray_icon(
            snap.cpu.temp_c if snap else None,
            gpu.temp_c if gpu else None,
            snap.memory.used_pct if snap else None,
            scale=max(1.0, float(self.devicePixelRatioF())),
            offline=failed,
        )
        self.tray.setIcon(icon)
        self.setWindowIcon(icon)

        if snap is None:
            self.tray.setToolTip(status)
            return
        cpu_line, gpu_line, ram_line, disk_line = format_tray_lines(snap, gpu)
        summary = tr("CPU: {0}\nGPU: {1}\nRAM: {2}\nDrive: {3}", cpu_line, gpu_line, ram_line, disk_line)
        self.tray.setToolTip(f"{status}\n{summary}" if status else summary)
        self.act_cpu.setText(f"CPU: {cpu_line}")
        self.act_gpu.setText(f"GPU: {gpu_line}")
        self.act_ram.setText(f"RAM: {ram_line}")
        self.act_disk.setText(tr("Drive: {0}", disk_line))

    def _write_config(self):
        if self.settings.write_mode == "off":
            return None, {}
        default = self.settings.effective_limits()
        return default, {key: resolve_limits(default, values)
                         for key, values in self._write_overrides.items()}

    def _drive_limits(self, key):
        dialog = WriteDialog(self, self.settings, self._write_overrides.get(key, {}))
        if dialog.exec() and self._last_good and any(
                d.statistics and d.statistics.key == key for d in self._last_good.disks):
            if dialog.values:
                self._write_overrides[key] = dialog.values
            else:
                self._write_overrides.pop(key, None)
            self._req_writes.emit(*self._write_config())
        dialog.deleteLater()

    def _check_writes(self, snap):
        if snap.timestamp <= self._write_after:
            return
        self._write_after = snap.timestamp
        active = {d.statistics.key for d in snap.disks if d.statistics}
        for cache in (self._write_sent, self._write_seen, self._write_overrides):
            for key in cache.keys() - active:
                del cache[key]
        for disk in snap.disks:
            v = disk.writes
            if not v or not v.episode or v.episode <= self._write_seen.get(v.key, 0):
                continue
            self._write_seen[v.key] = v.episode
            if (not v.entered or disk.io_stale or v.uncertain or not self.settings.alerts_enabled
                    or self.settings.write_mode != "alerts"):
                continue
            latest = self._worker.latest_writes
            if latest is not None:
                current = latest.get(disk.disk_id)
                if (not current or current.key != v.key or current.episode != v.episode
                        or current.uncertain):
                    continue
            now = time.monotonic()
            cooldown = max(600, self.settings.alert_cooldown_s)
            if now - self._write_sent.get(v.key, float("-inf")) < cooldown:
                continue
            self._write_sent[v.key] = now
            self.tray.showMessage(
                tr("{0} — Elevated writes", __app_name__), write_message(disk),
                QtWidgets.QSystemTrayIcon.MessageIcon.Warning, 5000)

    def _check_alerts(self, snap: SystemSnapshot) -> None:
        if self.settings.write_mode != "off" or self._write_sent or self._write_seen:
            self._check_writes(snap)
        if self.settings.alerts_enabled:
            now = time.monotonic()
            # Keep cooldowns through brief disconnects, then forget expired IDs.
            for key, sent in list(self._last_alert.items()):
                if now - sent >= self.settings.alert_cooldown_s:
                    del self._last_alert[key]
            if snap.cpu.temp_c is not None and snap.cpu.temp_c >= self.settings.cpu_crit_temp and self._can_alert("cpu", now):
                self.tray.showMessage(
                    tr("CPU overheating"),
                    f"CPU: {snap.cpu.temp_c:.0f}°C",
                    QtWidgets.QSystemTrayIcon.MessageIcon.Warning,
                    5000,
                )
            for gpu in snap.gpus:
                if gpu.temp_c is None or gpu.temp_c < self.settings.gpu_crit_temp:
                    continue
                if self._can_alert(f"gpu:{gpu.gpu_id}", now):
                    self.tray.showMessage(
                        tr("GPU overheating"),
                        f"GPU {gpu_label(gpu)}: {gpu.temp_c:.0f}°C",
                        QtWidgets.QSystemTrayIcon.MessageIcon.Warning,
                        5000,
                    )
            if snap.memory.used_pct is not None and snap.memory.used_pct >= self.settings.ram_crit_pct and self._can_alert("ram", now):
                self.tray.showMessage(
                    tr("High memory usage"),
                    tr("Used: {0:.0f}%", snap.memory.used_pct),
                    QtWidgets.QSystemTrayIcon.MessageIcon.Warning,
                    5000,
                )

    def _set_autostart(self, enabled: bool) -> None:
        target = autostart_desktop_path()
        try:
            if enabled:
                target.parent.mkdir(parents=True, exist_ok=True)
                root = app_root_dir()
                if root == Path("/usr/lib/tempmon"):
                    command = "/usr/bin/tempmon"
                    icon_val = "tempmon"
                else:
                    launcher = root / "launch_linux.sh"
                    command = f'/bin/bash "{launcher}"'
                    icon_val = str(root / "assets" / "tempmon.svg")
                target.write_text(
                    "[Desktop Entry]\n"
                    "Type=Application\n"
                    "Name=BRT™ TempMon\n"
                    "Comment=Lightweight Magpie-based System Monitor\n"
                    "Comment[ru]=Мониторинг оборудования на базе Magpie\n"
                    f'Exec={command} --minimized\n'
                    f"Icon={icon_val}\n"
                    "Terminal=false\n"
                    "Categories=System;Monitor;\n"
                    "X-KDE-autostart-after=panel\n",
                    encoding="utf-8",
                )
            elif target.exists():
                target.unlink()
        except OSError:
            QtWidgets.QMessageBox.warning(
                self, tr("Settings"), tr("Could not update the autostart entry at {0}.", target)
            )

    def _retranslate(self) -> None:
        set_language(self.settings.language, QtCore.QLocale.system().name())
        if self._smart_dialog:
            self._show_smart(self._smart_dialog.data.disk_id)
        self.btn_settings.setText(tr("Settings"))
        self.btn_hide.setText(tr("Minimize to tray"))
        self.btn_quit.setText(tr("Quit"))
        self.act_open.setText(tr("Show / hide window"))
        self.export_menu.setTitle(tr("De-identified diagnostic export"))
        self.act_settings.setText(tr("Settings..."))
        self.act_quit.setText(tr("Quit"))
        self.mem_card.lbl_title.setText(tr("Memory and swap / ZRAM"))
        self.disks_card.lbl_title.setText(tr("Drives"))
        for card in (self.cpu_card, self.mem_card, self.disks_card, *self._gpu_cards.values()):
            card.retranslate_toggle()
        if self._last_snap is None:
            self.lbl_status.setText(tr("Connecting to Magpie..."))
        else:
            self._update_status(self._last_snap)
        if self._last_good is None:
            self.cpu_card.lbl_main.setText(tr("Loading..."))
            self.mem_card.lbl_main.setText(tr("Loading..."))
            self.disks_card.lbl_empty.setText(tr("Loading..."))
        self._update_tray()

    def open_settings(self) -> None:
        dlg = SettingsDialog(
            self.settings,
            autostart_enabled=autostart_desktop_path().exists(),
            parent=self,
        )
        result = dlg.exec()
        dlg.deleteLater()
        if result == QtWidgets.QDialog.DialogCode.Accepted:
            previous = self.settings.language
            previous_config = self._write_config()
            previous_alerts = self.settings.write_mode, self.settings.alerts_enabled
            candidate = deepcopy(self.settings)
            want_autostart = dlg.apply_to(candidate)
            if not self._persist(candidate):
                return
            self.disks_card.writes_enabled = self.settings.write_mode != "off"
            if self.settings.write_mode == "off":
                self._write_overrides.clear()
            config = self._write_config()
            if config != previous_config:
                self._req_writes.emit(*config)
            if config != previous_config or previous_alerts != (
                    self.settings.write_mode, self.settings.alerts_enabled):
                self._write_after = time.monotonic()
            if previous != self.settings.language:
                self._retranslate()
            if want_autostart != autostart_desktop_path().exists():
                self._set_autostart(want_autostart)
            self._req_interval.emit(self.settings.update_interval_ms)
            self._apply_card_visibility()
            self._apply_theme()
            self._sync_view_flags()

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
        if self._last_good is not None:
            self._render_cards(self._last_good)

    def hideEvent(self, event: QtGui.QHideEvent) -> None:  # noqa: N802
        if self._smart_dialog:
            self._smart_dialog.close()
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
        self.quit_app()
        event.accept()

    @Slot()
    def quit_app(self) -> None:
        if self._quitting:
            return
        self._quitting = True
        self.tray.hide()
        self.hide()
        self._thread.requestInterruption()
        self._req_stop.emit()

    @Slot()
    def _wait_for_backend(self) -> None:
        # External quit (e.g. desktop logout) can bypass closeEvent.
        self.quit_app()
        self._thread.wait()

    @Slot()
    def _finish_quit(self) -> None:
        if self._quitting:
            QtWidgets.QApplication.quit()
