"""Compact card widgets for CPU, GPU(s), Memory, and Disks."""

from __future__ import annotations

import time
from collections.abc import Callable

from tempmon.i18n import telemetry_label, tr
from tempmon.models import (
    CpuSnapshot,
    DiskSnapshot,
    GpuSnapshot,
    MemorySnapshot,
    fmt_bytes,
    fmt_freq_mhz,
    fmt_pct,
    fmt_rate,
    fmt_temp,
    fmt_volts,
    fmt_watts,
)
from tempmon.qt_compat import QtCore, QtWidgets, Signal
from tempmon.smart import SmartCache
from tempmon.ui.smart import summary
from tempmon.ui.write_warnings import badge, details as write_details
from tempmon.ui.disk_statistics import StatisticsPanel
from tempmon.ui.sparkline import SparklineWidget
from tempmon.ui.theme import PaletteTheme


def _bar_chunk_color(pct: float | None, accent: str) -> str:
    if pct is None:
        return accent
    if pct >= 85.0:
        return "#f38ba8"
    if pct >= 65.0:
        return "#f9e2af"
    return accent


def _set_percent(bar: QtWidgets.QProgressBar, value: float | None) -> None:
    if value is None:
        bar.reset()
    else:
        bar.setValue(round(value))


def _make_bar() -> QtWidgets.QProgressBar:
    bar = QtWidgets.QProgressBar()
    bar.setRange(0, 100)
    bar.reset()
    bar.setTextVisible(False)
    bar.setFixedHeight(7)
    return bar


class CollapsibleCard(QtWidgets.QFrame):
    """Base card with header, summary rows, optional sparkline, and collapsible details."""

    toggled = Signal(str, bool)

    def __init__(
        self,
        key: str,
        title: str,
        expanded: bool = False,
        parent: QtWidgets.QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.key = key
        self.setObjectName("card")

        self._lay = QtWidgets.QVBoxLayout(self)
        self._lay.setContentsMargins(12, 10, 12, 10)
        self._lay.setSpacing(6)

        hdr = QtWidgets.QHBoxLayout()
        hdr.setSpacing(6)
        self.lbl_title = QtWidgets.QLabel(title)
        self.lbl_title.setObjectName("sec")
        self.lbl_title.setWordWrap(True)

        self._expanded = expanded
        self.btn_toggle = QtWidgets.QPushButton()
        self.retranslate_toggle()
        self.btn_toggle.setObjectName("linkbtn")
        self.btn_toggle.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        self.btn_toggle.clicked.connect(self._on_toggle)

        hdr.addWidget(self.lbl_title, 1)
        hdr.addWidget(self.btn_toggle, 0)
        self._lay.addLayout(hdr)

        self.body_layout = QtWidgets.QVBoxLayout()
        self.body_layout.setSpacing(4)
        self._lay.addLayout(self.body_layout)

        self.details_box = QtWidgets.QFrame()
        self.details_box.setObjectName("subbox")
        self.details_layout = QtWidgets.QVBoxLayout(self.details_box)
        self.details_layout.setContentsMargins(9, 7, 9, 7)
        self.details_layout.setSpacing(3)
        self.details_box.setVisible(expanded)
        self._lay.addWidget(self.details_box)

    def is_expanded(self) -> bool:
        return self._expanded

    def set_expanded(self, expanded: bool) -> None:
        self._expanded = expanded
        self.details_box.setVisible(expanded)
        self.retranslate_toggle()

    def retranslate_toggle(self) -> None:
        self.btn_toggle.setText(tr("Hide") if self._expanded else tr("Details"))

    def _on_toggle(self) -> None:
        new_state = not self.is_expanded()
        self.set_expanded(new_state)
        self.toggled.emit(self.key, new_state)


class CpuCard(CollapsibleCard):
    def __init__(self, expanded: bool = False, parent: QtWidgets.QWidget | None = None) -> None:
        super().__init__("cpu", "CPU", expanded=expanded, parent=parent)
        self.lbl_main = QtWidgets.QLabel(tr("Loading..."))
        self.lbl_main.setObjectName("val")
        self.lbl_main.setWordWrap(True)

        self.bar_usage = _make_bar()
        self.spark = SparklineWidget()

        self.lbl_cores_temp = QtWidgets.QLabel("")
        self.lbl_cores_temp.setObjectName("dim")
        self.lbl_cores_temp.setWordWrap(True)

        self.lbl_cores_load = QtWidgets.QLabel("")
        self.lbl_cores_load.setObjectName("dim")
        self.lbl_cores_load.setWordWrap(True)

        self.lbl_extra = QtWidgets.QLabel("")
        self.lbl_extra.setObjectName("dim")
        self.lbl_extra.setWordWrap(True)

        self.body_layout.addWidget(self.lbl_main)
        self.body_layout.addWidget(self.bar_usage)
        self.body_layout.addWidget(self.spark)

        self.details_layout.addWidget(self.lbl_cores_temp)
        self.details_layout.addWidget(self.lbl_cores_load)
        self.details_layout.addWidget(self.lbl_extra)

    def update_data(
        self,
        cpu: CpuSnapshot,
        history: list[float],
        show_spark: bool,
        theme: PaletteTheme,
    ) -> None:
        self.lbl_title.setText(f"CPU · {tr('Unknown CPU') if cpu.name == 'Unknown CPU' else cpu.name}")
        main_txt = "  |  ".join(
            [
                fmt_temp(cpu.temp_c),
                fmt_pct(cpu.total_usage_pct),
                fmt_freq_mhz(cpu.freq_mhz, as_ghz=True),
                fmt_watts(cpu.power_w),
            ]
        )
        self.lbl_main.setText(main_txt)

        pct = cpu.total_usage_pct
        _set_percent(self.bar_usage, pct)
        col = _bar_chunk_color(pct, theme.accent)
        self.bar_usage.setStyleSheet(
            f"QProgressBar::chunk {{ background-color: {col}; border-radius: 4px; }}"
        )

        self.spark.setVisible(show_spark)
        if show_spark:
            self.spark.set_theme_colors(theme.accent, theme.sub_bg)
            self.spark.set_values(history, 100.0)

        if self.is_expanded():
            if cpu.core_temps_c:
                t_parts = [
                    f"{k.replace('Core ', 'C')}: {fmt_temp(v)}"
                    for k, v in cpu.core_temps_c.items()
                ]
                self.lbl_cores_temp.setText(tr("Core temps: ") + "  ".join(t_parts))
            else:
                self.lbl_cores_temp.setText(tr("Core temps: N/A"))

            if cpu.core_usage_pct:
                u_parts = []
                for idx, u in enumerate(cpu.core_usage_pct):
                    f_str = ""
                    if idx < len(cpu.core_freqs_mhz) and cpu.core_freqs_mhz[idx] is not None:
                        f_str = f" ({cpu.core_freqs_mhz[idx]:.0f}M)"
                    u_parts.append(f"T{idx}: {fmt_pct(u)}{f_str}")
                self.lbl_cores_load.setText(tr("Threads: ") + " · ".join(u_parts))
            else:
                self.lbl_cores_load.setText(tr("Threads: N/A"))

            thr = telemetry_label(cpu.throttle_summary)
            gov = cpu.governor or tr("N/A")
            drv = cpu.driver or tr("N/A")
            self.lbl_extra.setText(
                tr(
                    "Voltage: {0}  |  Throttling: {1}  |  Governor: {2} ({3})",
                    fmt_volts(cpu.voltage_v),
                    thr,
                    gov,
                    drv,
                )
            )


class GpuCard(CollapsibleCard):
    def __init__(
        self,
        gpu_id: str,
        expanded: bool = True,
        parent: QtWidgets.QWidget | None = None,
    ) -> None:
        super().__init__(f"gpu:{gpu_id}", f"GPU · {gpu_id}", expanded=expanded, parent=parent)
        self.gpu_id = gpu_id

        self.lbl_main = QtWidgets.QLabel(tr("Loading..."))
        self.lbl_main.setObjectName("val")
        self.lbl_main.setWordWrap(True)

        self.bar_util = _make_bar()
        self.lbl_vram = QtWidgets.QLabel(tr("VRAM: N/A"))
        self.lbl_vram.setObjectName("dim")
        self.bar_vram = _make_bar()

        self.spark = SparklineWidget()

        self.lbl_engines = QtWidgets.QLabel("")
        self.lbl_engines.setObjectName("dim")
        self.lbl_engines.setWordWrap(True)

        self.lbl_temps_power = QtWidgets.QLabel("")
        self.lbl_temps_power.setObjectName("dim")
        self.lbl_temps_power.setWordWrap(True)

        self.lbl_clocks_pcie = QtWidgets.QLabel("")
        self.lbl_clocks_pcie.setObjectName("dim")
        self.lbl_clocks_pcie.setWordWrap(True)

        self.lbl_procs = QtWidgets.QLabel("")
        self.lbl_procs.setObjectName("dim")
        self.lbl_procs.setWordWrap(True)

        self.body_layout.addWidget(self.lbl_main)
        self.body_layout.addWidget(self.bar_util)
        self.body_layout.addWidget(self.lbl_vram)
        self.body_layout.addWidget(self.bar_vram)
        self.body_layout.addWidget(self.spark)

        self.details_layout.addWidget(self.lbl_engines)
        self.details_layout.addWidget(self.lbl_temps_power)
        self.details_layout.addWidget(self.lbl_clocks_pcie)
        self.details_layout.addWidget(self.lbl_procs)

    def update_data(
        self,
        gpu: GpuSnapshot,
        history: list[float],
        show_spark: bool,
        show_procs: bool,
        theme: PaletteTheme,
    ) -> None:
        drv = f" · {gpu.driver}" if gpu.driver else ""
        self.lbl_title.setText(f"GPU · {tr('Unknown GPU') if gpu.name == 'Unknown GPU' else gpu.name}{drv}")

        self.lbl_main.setText(
            "  |  ".join(
                [
                    fmt_temp(gpu.temp_c),
                    fmt_pct(gpu.utilization_pct),
                    fmt_freq_mhz(gpu.clock_mhz),
                    fmt_watts(gpu.power_card_w),
                ]
            )
        )

        util = gpu.utilization_pct
        _set_percent(self.bar_util, util)
        u_col = _bar_chunk_color(util, theme.accent)
        self.bar_util.setStyleSheet(
            f"QProgressBar::chunk {{ background-color: {u_col}; border-radius: 4px; }}"
        )

        if gpu.vram_total_bytes and gpu.vram_used_bytes is not None:
            vpct = 100.0 * gpu.vram_used_bytes / gpu.vram_total_bytes
            vram_txt = (
                f"VRAM: {fmt_bytes(gpu.vram_used_bytes)} / {fmt_bytes(gpu.vram_total_bytes)} "
                f"({vpct:.0f}%)"
            )
            self.bar_vram.setValue(int(round(vpct)))
            v_col = _bar_chunk_color(vpct, theme.title)
        else:
            vram_txt = tr("VRAM: N/A")
            self.bar_vram.reset()
            v_col = theme.title

        if gpu.gtt_total_bytes and gpu.gtt_used_bytes is not None:
            vram_txt += f"   |   GTT: {fmt_bytes(gpu.gtt_used_bytes)} / {fmt_bytes(gpu.gtt_total_bytes)}"
        else:
            vram_txt += tr("   |   GTT: N/A")

        self.lbl_vram.setText(vram_txt)
        self.bar_vram.setStyleSheet(
            f"QProgressBar::chunk {{ background-color: {v_col}; border-radius: 4px; }}"
        )

        self.spark.setVisible(show_spark)
        if show_spark:
            self.spark.set_theme_colors(theme.title, theme.sub_bg)
            self.spark.set_values(history, 100.0)

        if self.is_expanded():
            video_val = gpu.video_pct
            if video_val is None and (gpu.encoder_pct is not None or gpu.decoder_pct is not None):
                vals = [v for v in (gpu.encoder_pct, gpu.decoder_pct) if v is not None]
                video_val = max(vals) if vals else None

            self.lbl_engines.setText(
                tr(
                    "Engines: Render/3D {0} · Compute {1} · Video {2} · Copy {3}",
                    fmt_pct(gpu.render_pct),
                    fmt_pct(gpu.compute_pct),
                    fmt_pct(video_val),
                    fmt_pct(gpu.copy_pct),
                )
            )

            fan_txt = (
                f"{gpu.fan_rpm:.0f} RPM"
                if gpu.fan_rpm is not None
                else tr("N/A")
            )
            if gpu.fan_pwm_pct is not None:
                fan_txt += f" ({gpu.fan_pwm_pct:.0f}% PWM)"
            else:
                fan_txt += tr(" (PWM N/A)")

            self.lbl_temps_power.setText(
                tr(
                    "Temp: GPU {0} · VRAM {1} (ch max {2}) · MCtrl {3} · PCIe {4}\nPower: Board {5} (limit {6}) · Chip {7} · Voltage {8} · Fan {9}",
                    fmt_temp(gpu.temp_c),
                    fmt_temp(gpu.vram_temp_c),
                    fmt_temp(gpu.vram_ch_max_temp_c),
                    fmt_temp(gpu.mctrl_temp_c),
                    fmt_temp(gpu.pcie_temp_c),
                    fmt_watts(gpu.power_card_w),
                    fmt_watts(gpu.power_max_w, 0),
                    fmt_watts(gpu.power_chip_w),
                    fmt_volts(gpu.voltage_v),
                    fan_txt,
                )
            )

            gt0_txt = (
                f"{fmt_freq_mhz(gpu.gt0_clock_mhz)}/{fmt_freq_mhz(gpu.gt0_max_mhz)}"
                if (gpu.gt0_clock_mhz is not None or gpu.gt0_max_mhz is not None)
                else f"{fmt_freq_mhz(gpu.clock_mhz)}/{fmt_freq_mhz(gpu.clock_max_mhz)}"
            )
            gt1_txt = (
                f"{fmt_freq_mhz(gpu.gt1_clock_mhz)}/{fmt_freq_mhz(gpu.gt1_max_mhz)}"
                if (gpu.gt1_clock_mhz is not None or gpu.gt1_max_mhz is not None)
                else tr("N/A")
            )
            pcie_cur = (
                f"Gen{gpu.pcie_gen} x{gpu.pcie_lanes}"
                if (gpu.pcie_gen and gpu.pcie_lanes)
                else tr("N/A")
            )
            pcie_max = (
                f"Gen{gpu.max_pcie_gen} x{gpu.max_pcie_lanes}"
                if (gpu.max_pcie_gen and gpu.max_pcie_lanes)
                else tr("N/A")
            )
            thr = telemetry_label(gpu.throttle_reasons)
            self.lbl_clocks_pcie.setText(
                tr(
                    "Clocks: GT0 {0} · GT1(Media) {1} · Mem {2}\nPCIe: {3} (max {4}) · Throttling: {5}",
                    gt0_txt,
                    gt1_txt,
                    fmt_freq_mhz(gpu.mem_clock_mhz),
                    pcie_cur,
                    pcie_max,
                    thr,
                )
            )

            self.lbl_procs.setVisible(show_procs)
            if show_procs:
                if gpu.processes:
                    top_lines = [tr("Top 5 GPU processes:")]
                    for p in gpu.processes[:5]:
                        top_lines.append(
                            f"  • {p.name} ({p.pid}) [{telemetry_label(p.kind)}]: "
                            f"VRAM {fmt_bytes(p.vram_bytes, 0)} · GPU {fmt_pct(p.gpu_pct)}"
                        )
                    self.lbl_procs.setText("\n".join(top_lines))
                else:
                    self.lbl_procs.setText(tr("GPU processes: no active clients"))


class MemoryCard(CollapsibleCard):
    def __init__(self, expanded: bool = False, parent: QtWidgets.QWidget | None = None) -> None:
        super().__init__("memory", tr("Memory and swap / ZRAM"), expanded=expanded, parent=parent)
        self.lbl_main = QtWidgets.QLabel(tr("Loading..."))
        self.lbl_main.setObjectName("val")
        self.lbl_main.setWordWrap(True)

        self.bar_ram = _make_bar()
        self.spark = SparklineWidget()

        self.lbl_extra = QtWidgets.QLabel("")
        self.lbl_extra.setObjectName("dim")
        self.lbl_extra.setWordWrap(True)

        self.body_layout.addWidget(self.lbl_main)
        self.body_layout.addWidget(self.bar_ram)
        self.body_layout.addWidget(self.spark)
        self.details_layout.addWidget(self.lbl_extra)

    def update_data(
        self,
        mem: MemorySnapshot,
        history: list[float],
        show_spark: bool,
        theme: PaletteTheme,
    ) -> None:
        if mem.total_bytes and mem.used_bytes is not None:
            self.lbl_main.setText(
                tr(
                    "RAM: {0} / {1} ({2})  ·  Available: {3}",
                    fmt_bytes(mem.used_bytes),
                    fmt_bytes(mem.total_bytes),
                    fmt_pct(mem.used_pct),
                    fmt_bytes(mem.available_bytes),
                )
            )
            _set_percent(self.bar_ram, mem.used_pct)
        else:
            self.lbl_main.setText(tr("RAM: N/A"))
            self.bar_ram.reset()

        col = _bar_chunk_color(mem.used_pct, theme.ok_fg)
        self.bar_ram.setStyleSheet(
            f"QProgressBar::chunk {{ background-color: {col}; border-radius: 4px; }}"
        )

        self.spark.setVisible(show_spark)
        if show_spark:
            self.spark.set_theme_colors(theme.ok_fg, theme.sub_bg)
            self.spark.set_values(history, 100.0)

        if self.is_expanded():
            swap_txt = (
                f"{fmt_bytes(mem.swap_used_bytes)} / {fmt_bytes(mem.swap_total_bytes)}"
                if mem.swap_total_bytes
                else tr("Disabled / N/A")
            )
            if mem.zram_orig_bytes and mem.zram_orig_bytes > 0:
                ratio = (
                    mem.zram_orig_bytes / mem.zram_compr_bytes
                    if mem.zram_compr_bytes
                    else 0.0
                )
                zram_txt = (
                    tr(
                        "ZRAM: compressed {0} from {1} ({2:.2f}x), RAM used: {3} (included in RAM usage)",
                        fmt_bytes(mem.zram_compr_bytes),
                        fmt_bytes(mem.zram_orig_bytes),
                        ratio,
                        fmt_bytes(mem.zram_mem_used_bytes),
                    )
                )
            else:
                zram_txt = tr("ZRAM: N/A / unused")

            self.lbl_extra.setText(
                tr(
                    "Swap: {0}  |  Cache: {1}  |  Buffers: {2}\n{3}",
                    swap_txt,
                    fmt_bytes(mem.cached_bytes),
                    fmt_bytes(mem.buffers_bytes),
                    zram_txt,
                )
            )


class DisksCard(CollapsibleCard):
    limits_requested = Signal(object)
    reset_requested = Signal(object, object)

    def __init__(
        self,
        on_smart_request: Callable[[str], None],
        smart: SmartCache,
        expanded: bool = False,
        parent: QtWidgets.QWidget | None = None,
    ) -> None:
        super().__init__("disks", tr("Drives"), expanded=expanded, parent=parent)
        self._expanded_keys = set()
        self._barriers = {}
        self.writes_enabled = False
        self.offline = False
        self.smart = smart
        self._on_smart_request = on_smart_request
        self._rows: dict[str, dict[str, object]] = {}

        self.lbl_empty = QtWidgets.QLabel(tr("Loading..."))
        self.lbl_empty.setObjectName("dim")
        self.body_layout.addWidget(self.lbl_empty)

    def _create_disk_row(self, disk_id: str) -> dict[str, object]:
        box = QtWidgets.QFrame()
        box.setObjectName("subbox")
        lay = QtWidgets.QVBoxLayout(box)
        lay.setContentsMargins(9, 7, 9, 7)
        lay.setSpacing(3)

        top = QtWidgets.QHBoxLayout()
        lbl_name = QtWidgets.QLabel(disk_id)
        lbl_name.setObjectName("val")
        lbl_name.setTextFormat(QtCore.Qt.TextFormat.PlainText)
        lbl_name.setWordWrap(True)
        btn_smart = QtWidgets.QPushButton("SMART")
        btn_smart.setFixedHeight(22)
        btn_smart.clicked.connect(lambda _=False, did=disk_id: self._on_smart_request(did))
        top.addWidget(lbl_name, 1)
        top.addWidget(btn_smart, 0)

        bar = _make_bar()
        lbl_stats = QtWidgets.QLabel("")
        lbl_stats.setObjectName("dim")
        lbl_stats.setWordWrap(True)

        lbl_extra = QtWidgets.QLabel("")
        lbl_extra.setObjectName("dim")
        lbl_extra.setWordWrap(True)

        lay.addLayout(top)
        lay.addWidget(bar)
        line = QtWidgets.QHBoxLayout()
        toggle = QtWidgets.QPushButton()
        toggle.setObjectName("linkbtn")
        toggle.setCheckable(True)
        toggle.clicked.connect(lambda checked: self._toggle_stats(disk_id, checked))
        line.addWidget(lbl_stats, 1)
        line.addWidget(toggle)
        lay.addLayout(line)
        warning = QtWidgets.QLabel()
        warning.setWordWrap(True)
        lay.addWidget(warning)
        lay.addWidget(lbl_extra)

        self.body_layout.addWidget(box)
        return {
            "box": box,
            "lbl_name": lbl_name,
            "btn_smart": btn_smart,
            "toggle": toggle,
            "bar": bar,
            "lbl_stats": lbl_stats,
            "warning": warning,
            "lbl_extra": lbl_extra,
        }

    def _toggle_stats(self, name, checked):
        row = self._rows[name]
        key = row["key"]
        if checked:
            self._expanded_keys.add(key)
        else:
            self._expanded_keys.discard(key)
        self._render_stats(name)

    def _render_stats(self, name):
        row = self._rows[name]
        key = row["key"]
        opened = key in self._expanded_keys
        row["toggle"].setText(("▾ " if opened else "▸ ") + tr("Statistics"))
        row["toggle"].setChecked(opened)
        panel = row.get("panel")
        if not opened:
            if panel:
                panel.hide()
            return
        if not panel:
            panel = row["panel"] = StatisticsPanel()
            row["box"].layout().addWidget(panel)
            panel.configure.clicked.connect(lambda: self.limits_requested.emit(row["key"]))
            panel.reset.clicked.connect(lambda: self._confirm_reset(name))
        stats = row["disk"].statistics
        pending = bool(stats and stats.epoch < self._barriers.get(key, 0))
        panel.render(stats, pending, self.offline or row["disk"].io_stale)
        v = row["disk"].writes if self.writes_enabled else None
        panel.configure.setText(tr("Drive thresholds"))
        panel.configure.setVisible(bool(v and not pending))
        panel.writes.setVisible(bool(v and not pending))
        if v and not pending:
            panel.writes.setText(write_details(v, self.offline or row["disk"].io_stale))
        panel.show()

    def _confirm_reset(self, name):
        key = self._rows[name]["key"]
        box = QtWidgets.QMessageBox(self)
        box.setWindowTitle(tr("Statistics"))
        box.setTextFormat(QtCore.Qt.TextFormat.PlainText)
        box.setText(tr("Reset session statistics and write learning for {0}? Kernel counters will be kept.", name))
        ok = box.addButton(tr("Reset"), QtWidgets.QMessageBox.ButtonRole.AcceptRole)
        cancel = box.addButton(tr("Cancel"), QtWidgets.QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(cancel)
        box.exec()
        confirmed = box.clickedButton() == ok
        box.deleteLater()
        if confirmed and self._rows.get(name, {}).get("key") == key:
            barrier = time.monotonic_ns()
            self._barriers[key] = barrier
            self._rows[name]["warning"].hide()
            self.reset_requested.emit(key, barrier)
            self._render_stats(name)

    def update_data(self, disks: list[DiskSnapshot], theme: PaletteTheme) -> None:
        self.lbl_empty.setText(tr("No drives detected"))
        self.lbl_empty.setVisible(len(disks) == 0)
        present_ids = {d.disk_id for d in disks}
        keys = {d.statistics.key if d.statistics else d.disk_id for d in disks}
        self._expanded_keys.intersection_update(keys)
        self._barriers = {k: v for k, v in self._barriers.items() if k in keys}

        for stale in list(self._rows.keys()):
            if stale not in present_ids:
                row = self._rows.pop(stale)
                w = row["box"]
                assert isinstance(w, QtWidgets.QWidget)
                self.body_layout.removeWidget(w)
                w.deleteLater()

        show_details = self.is_expanded()
        self.details_box.setVisible(False)  # Disk details live inside each disk row

        for disk in disks:
            row = self._rows.get(disk.disk_id)
            if row is None:
                row = self._create_disk_row(disk.disk_id)
                self._rows[disk.disk_id] = row

            row["disk"] = disk
            row["key"] = disk.statistics.key if disk.statistics else disk.disk_id
            self._render_stats(disk.disk_id)
            warning = row["warning"]
            v = disk.writes if self.writes_enabled else None
            stale = self.offline or disk.io_stale
            pending = disk.statistics and disk.statistics.epoch < self._barriers.get(row["key"], 0)
            label = badge(v, stale) if v and not pending else ""
            if self.writes_enabled and disk.statistics and not v:
                label = tr("Insufficient data")
            warning.setVisible(bool(label))
            if label:
                warning.setText(label)
                color = theme.subtext
                if v and v.episode and not stale and not v.uncertain:
                    color = theme.warn_fg if theme.is_dark else "#8d5000"
                style = f"color: {color};"
                if warning.styleSheet() != style:
                    warning.setStyleSheet(style)
            lbl_name = row["lbl_name"]
            btn_smart = row["btn_smart"]
            bar = row["bar"]
            lbl_stats = row["lbl_stats"]
            lbl_extra = row["lbl_extra"]

            sys_tag = tr(" · System") if disk.is_system else ""
            cap = fmt_bytes(disk.capacity_bytes, 0) if disk.capacity_bytes else tr("N/A")
            model = tr("Unknown Disk") if disk.model == "Unknown Disk" else disk.model
            lbl_name.setText(f"{model} ({disk.disk_id} · {telemetry_label(disk.kind)} · {cap}{sys_tag})")  # type: ignore[attr-defined]
            cached = self.smart.last.get(disk.disk_id)
            btn_smart.setEnabled(disk.disk_id not in self.smart.pending
                                 and self.smart.current.get(disk.disk_id) is not None
                                 and (cached is not None or disk.disk_id not in self.smart.uncertain))
            btn_smart.setVisible(show_details and (cached is not None or disk.smart_interface is not None))  # type: ignore[attr-defined]

            busy = disk.busy_pct
            _set_percent(bar, busy)  # type: ignore[attr-defined]
            col = _bar_chunk_color(busy, theme.accent)
            bar.setStyleSheet(  # type: ignore[attr-defined]
                f"QProgressBar::chunk {{ background-color: {col}; border-radius: 4px; }}"
            )

            lbl_stats.setText(  # type: ignore[attr-defined]
                tr(
                    "Temp: {0}  |  Busy: {1}  |  R: {2} · W: {3}",
                    fmt_temp(disk.temp_c),
                    fmt_pct(busy),
                    fmt_rate(disk.rx_bytes_ps),
                    fmt_rate(disk.tx_bytes_ps),
                )
            )

            if disk.io_stale or self.offline or (disk.statistics and disk.statistics.stale and disk.statistics.session):
                lbl_stats.setText(lbl_stats.text() + " · " + tr("Stale data"))
            lbl_extra.setVisible(show_details)  # type: ignore[attr-defined]
            if show_details:
                parts = []
                if disk.response_time_ms is not None:
                    parts.append(tr("Response time: {0:.1f} ms", disk.response_time_ms))
                if disk.extra_temps_c:
                    parts.append(
                        tr("Sensors: ") + ", ".join(f"{k} {v:.0f}°C" for k, v in disk.extra_temps_c.items())
                    )
                if disk.rotation_rate:
                    parts.append(f"{disk.rotation_rate} RPM")
                if disk.is_rotational:
                    parts.append(tr("HDD (no forced wake-up)"))
                if cached:
                    parts.append(summary(cached, disk.disk_id in self.smart.failed))
                lbl_extra.setText(" · ".join(parts) if parts else f"SMART: {disk.smart_interface or tr('N/A')}")  # type: ignore[attr-defined]
