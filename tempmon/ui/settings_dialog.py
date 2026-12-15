"""Settings dialog for TempMon."""

from __future__ import annotations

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
        self.setWindowTitle(f"Настройки {__app_name__}")
        self.setMinimumWidth(360)

        lay = QtWidgets.QVBoxLayout(self)
        lay.setSpacing(10)

        form = QtWidgets.QFormLayout()
        form.setSpacing(8)

        self.spin_interval = QtWidgets.QSpinBox()
        self.spin_interval.setRange(500, 10000)
        self.spin_interval.setSingleStep(500)
        self.spin_interval.setSuffix(" мс")
        self.spin_interval.setValue(settings.update_interval_ms)
        form.addRow("Интервал опроса:", self.spin_interval)

        self.cmb_theme = QtWidgets.QComboBox()
        self.cmb_theme.addItem("Авто (тема KDE)", "auto")
        self.cmb_theme.addItem("Тёмная", "dark")
        self.cmb_theme.addItem("Светлая", "light")
        idx = self.cmb_theme.findData(settings.theme_mode)
        self.cmb_theme.setCurrentIndex(max(0, idx))
        form.addRow("Тема оформления:", self.cmb_theme)

        self.spin_cpu_crit = QtWidgets.QSpinBox()
        self.spin_cpu_crit.setRange(50, 110)
        self.spin_cpu_crit.setSuffix(" °C")
        self.spin_cpu_crit.setValue(int(settings.cpu_crit_temp))
        form.addRow("Порог тревоги CPU:", self.spin_cpu_crit)

        self.spin_gpu_crit = QtWidgets.QSpinBox()
        self.spin_gpu_crit.setRange(50, 115)
        self.spin_gpu_crit.setSuffix(" °C")
        self.spin_gpu_crit.setValue(int(settings.gpu_crit_temp))
        form.addRow("Порог тревоги GPU:", self.spin_gpu_crit)

        self.spin_ram_crit = QtWidgets.QSpinBox()
        self.spin_ram_crit.setRange(50, 99)
        self.spin_ram_crit.setSuffix(" %")
        self.spin_ram_crit.setValue(int(settings.ram_crit_pct))
        form.addRow("Порог тревоги RAM:", self.spin_ram_crit)

        lay.addLayout(form)

        self.chk_cpu = QtWidgets.QCheckBox("Показывать секцию CPU")
        self.chk_cpu.setChecked(settings.show_cpu)
        self.chk_gpu = QtWidgets.QCheckBox("Показывать секцию GPU")
        self.chk_gpu.setChecked(settings.show_gpu)
        self.chk_mem = QtWidgets.QCheckBox("Показывать секцию памяти / ZRAM")
        self.chk_mem.setChecked(settings.show_memory)
        self.chk_disks = QtWidgets.QCheckBox("Показывать секцию накопителей")
        self.chk_disks.setChecked(settings.show_disks)
        self.chk_spark = QtWidgets.QCheckBox("Мини-графики истории (sparklines)")
        self.chk_spark.setChecked(settings.show_sparklines)
        self.chk_gpu_procs = QtWidgets.QCheckBox("Показывать процессы GPU (в деталях)")
        self.chk_gpu_procs.setChecked(settings.show_gpu_processes)
        self.chk_alerts = QtWidgets.QCheckBox("Уведомления о перегреве / заполнении RAM")
        self.chk_alerts.setChecked(settings.alerts_enabled)
        self.chk_close_tray = QtWidgets.QCheckBox("Сворачивать в трей при закрытии окна")
        self.chk_close_tray.setChecked(settings.close_to_tray)
        self.chk_autostart = QtWidgets.QCheckBox("Автозапуск при входе в KDE Plasma")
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

        btns = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.StandardButton.Ok
            | QtWidgets.QDialogButtonBox.StandardButton.Cancel
        )
        btns.accepted.connect(self.accept)
        btns.rejected.connect(self.reject)
        lay.addWidget(btns)

    def apply_to(self, settings: TempMonSettings) -> bool:
        settings.update_interval_ms = self.spin_interval.value()
        settings.theme_mode = str(self.cmb_theme.currentData())
        settings.cpu_crit_temp = float(self.spin_cpu_crit.value())
        settings.gpu_crit_temp = float(self.spin_gpu_crit.value())
        settings.ram_crit_pct = float(self.spin_ram_crit.value())
        settings.show_cpu = self.chk_cpu.isChecked()
        settings.show_gpu = self.chk_gpu.isChecked()
        settings.show_memory = self.chk_mem.isChecked()
        settings.show_disks = self.chk_disks.isChecked()
        settings.show_sparklines = self.chk_spark.isChecked()
        settings.show_gpu_processes = self.chk_gpu_procs.isChecked()
        settings.alerts_enabled = self.chk_alerts.isChecked()
        settings.close_to_tray = self.chk_close_tray.isChecked()
        return self.chk_autostart.isChecked()
