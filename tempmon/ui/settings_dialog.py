"""Settings dialog for TempMon."""

from __future__ import annotations

from dataclasses import replace

from tempmon.ui.write_warnings import WriteDialog
from tempmon.i18n import tr
from tempmon.qt_compat import QtWidgets
from tempmon.settings import TempMonSettings
from tempmon import __app_name__


class SettingsDialog(QtWidgets.QDialog):
    """Modal configuration dialog."""

    def __init__(
        self,
        settings: TempMonSettings,
        autostart_enabled: bool,
        parent: QtWidgets.QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(tr("{0} settings", __app_name__))
        self.setMinimumWidth(360)

        lay = QtWidgets.QVBoxLayout(self)
        lay.setSpacing(10)

        form = QtWidgets.QFormLayout()
        form.setSpacing(8)

        self.cmb_language = QtWidgets.QComboBox()
        self.cmb_language.addItem(tr("System default"), "system")
        self.cmb_language.addItem("English", "en")
        self.cmb_language.addItem("Русский", "ru")
        self.cmb_language.setCurrentIndex(self.cmb_language.findData(settings.language))
        form.addRow(tr("Language:"), self.cmb_language)

        self.spin_interval = QtWidgets.QSpinBox()
        self.spin_interval.setRange(500, 10000)
        self.spin_interval.setSingleStep(500)
        self.spin_interval.setSuffix(tr(" ms"))
        self.spin_interval.setValue(settings.update_interval_ms)
        form.addRow(tr("Polling interval:"), self.spin_interval)

        self.cmb_theme = QtWidgets.QComboBox()
        self.cmb_theme.addItem(tr("Auto (KDE theme)"), "auto")
        self.cmb_theme.addItem(tr("Dark"), "dark")
        self.cmb_theme.addItem(tr("Light"), "light")
        idx = self.cmb_theme.findData(settings.theme_mode)
        self.cmb_theme.setCurrentIndex(max(0, idx))
        form.addRow(tr("Theme:"), self.cmb_theme)

        self.spin_cpu_crit = QtWidgets.QDoubleSpinBox()
        self.spin_cpu_crit.setDecimals(2)
        self.spin_cpu_crit.setRange(50, 110)
        self.spin_cpu_crit.setSuffix(" °C")
        self.spin_cpu_crit.setValue(settings.cpu_crit_temp)
        self._initial_cpu_crit = self.spin_cpu_crit.value()
        form.addRow(tr("CPU alert threshold:"), self.spin_cpu_crit)

        self.spin_gpu_crit = QtWidgets.QDoubleSpinBox()
        self.spin_gpu_crit.setDecimals(2)
        self.spin_gpu_crit.setRange(50, 115)
        self.spin_gpu_crit.setSuffix(" °C")
        self.spin_gpu_crit.setValue(settings.gpu_crit_temp)
        self._initial_gpu_crit = self.spin_gpu_crit.value()
        form.addRow(tr("GPU alert threshold:"), self.spin_gpu_crit)

        self.spin_ram_crit = QtWidgets.QDoubleSpinBox()
        self.spin_ram_crit.setDecimals(2)
        self.spin_ram_crit.setRange(50, 99)
        self.spin_ram_crit.setSuffix(" %")
        self.spin_ram_crit.setValue(settings.ram_crit_pct)
        self._initial_ram_crit = self.spin_ram_crit.value()
        form.addRow(tr("RAM alert threshold:"), self.spin_ram_crit)

        lay.addLayout(form)

        self.chk_cpu = QtWidgets.QCheckBox(tr("Show CPU"))
        self.chk_cpu.setChecked(settings.show_cpu)
        self.chk_gpu = QtWidgets.QCheckBox(tr("Show GPU"))
        self.chk_gpu.setChecked(settings.show_gpu)
        self.chk_mem = QtWidgets.QCheckBox(tr("Show memory / ZRAM"))
        self.chk_mem.setChecked(settings.show_memory)
        self.chk_disks = QtWidgets.QCheckBox(tr("Show drives"))
        self.chk_disks.setChecked(settings.show_disks)
        self.chk_spark = QtWidgets.QCheckBox(tr("Show sparklines"))
        self.chk_spark.setChecked(settings.show_sparklines)
        self.chk_gpu_procs = QtWidgets.QCheckBox(tr("Show GPU processes in details"))
        self.chk_gpu_procs.setChecked(settings.show_gpu_processes)
        self.chk_alerts = QtWidgets.QCheckBox(tr("Enable system alerts"))
        self.chk_alerts.setChecked(settings.alerts_enabled)
        self.chk_close_tray = QtWidgets.QCheckBox(tr("Minimize to tray on close"))
        self.chk_close_tray.setChecked(settings.close_to_tray)
        self.chk_autostart = QtWidgets.QCheckBox(tr("Start at login (KDE Plasma)"))
        self.chk_autostart.setChecked(autostart_enabled)

        for w in (
            self.chk_cpu,
            self.chk_gpu,
            self.chk_mem,
            self.chk_disks,
            self.chk_spark,
            self.chk_gpu_procs,
            self.chk_alerts,
            self.chk_close_tray,
            self.chk_autostart,
        ):
            lay.addWidget(w)

        self.writes = replace(settings)
        button = QtWidgets.QPushButton(tr("Drive write warnings"))
        button.clicked.connect(self.edit_writes)
        lay.addWidget(button)

        btns = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.StandardButton.Ok
            | QtWidgets.QDialogButtonBox.StandardButton.Cancel
        )
        btns.button(QtWidgets.QDialogButtonBox.StandardButton.Cancel).setText(tr("Cancel"))
        btns.accepted.connect(self.accept)
        btns.rejected.connect(self.reject)
        lay.addWidget(btns)

    def edit_writes(self):
        dialog = WriteDialog(self, self.writes)
        if dialog.exec():
            self.writes.write_limits = dialog.values
            self.writes.write_profile = dialog.profile.currentData()
            self.writes.write_mode = dialog.mode.currentData()
        dialog.deleteLater()

    def apply_to(self, settings: TempMonSettings) -> bool:
        settings.write_limits = self.writes.write_limits
        settings.write_profile = self.writes.write_profile
        settings.write_mode = self.writes.write_mode
        settings.language = self.cmb_language.currentData()
        settings.update_interval_ms = self.spin_interval.value()
        settings.theme_mode = str(self.cmb_theme.currentData())
        if self.spin_cpu_crit.value() != self._initial_cpu_crit:
            settings.cpu_crit_temp = self.spin_cpu_crit.value()
        if self.spin_gpu_crit.value() != self._initial_gpu_crit:
            settings.gpu_crit_temp = self.spin_gpu_crit.value()
        if self.spin_ram_crit.value() != self._initial_ram_crit:
            settings.ram_crit_pct = self.spin_ram_crit.value()
        settings.show_cpu = self.chk_cpu.isChecked()
        settings.show_gpu = self.chk_gpu.isChecked()
        settings.show_memory = self.chk_mem.isChecked()
        settings.show_disks = self.chk_disks.isChecked()
        settings.show_sparklines = self.chk_spark.isChecked()
        settings.show_gpu_processes = self.chk_gpu_procs.isChecked()
        settings.alerts_enabled = self.chk_alerts.isChecked()
        settings.close_to_tray = self.chk_close_tray.isChecked()
        return self.chk_autostart.isChecked()
