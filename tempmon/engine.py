"""Background telemetry worker thread combining Magpie IPC and supplemental collectors."""

from __future__ import annotations

import logging
import math
import time
from collections import deque
from dataclasses import replace
from pathlib import Path

from tempmon.collectors import CpuExtraCollector, DiskExtraCollector, GpuExtraCollector
from tempmon.disk_stats import Sessions
from tempmon.magpie_client import MagpieClient, MagpieError
from tempmon.models import (
    CpuSnapshot,
    DiskSmartSnapshot,
    DiskSnapshot,
    GpuProcessInfo,
    GpuSnapshot,
    MemorySnapshot,
    SystemSnapshot,
)
from tempmon.proto import disks_pb2, gpus_pb2
from tempmon.qt_compat import QtCore, Signal, Slot

log = logging.getLogger(__name__)

_DISK_KIND_NAMES = {
    disks_pb2.DiskKind.HDD: "HDD",
    disks_pb2.DiskKind.SSD: "SSD",
    disks_pb2.DiskKind.NVMe: "NVMe",
    disks_pb2.DiskKind.eMMC: "eMMC",
    disks_pb2.DiskKind.SD: "SD",
    disks_pb2.DiskKind.iSCSI: "iSCSI",
    disks_pb2.DiskKind.Floppy: "Floppy",
    disks_pb2.DiskKind.Optical: "Optical",
    disks_pb2.DiskKind.ThumbDrive: "USB",
}

_PROC_KIND_NAMES = {
    gpus_pb2.Process.Kind.Graphical: "3D",
    gpus_pb2.Process.Kind.Compute: "Compute",
    gpus_pb2.Process.Kind.GraphicalCompute: "3D+Compute",
}

_SMART_RESULT_NAMES = {
    disks_pb2.SmartData.TestResult.Success: "OK",
    disks_pb2.SmartData.TestResult.Aborted: "Aborted",
    disks_pb2.SmartData.TestResult.FatalError: "Fatal Error",
    disks_pb2.SmartData.TestResult.InProgress: "In Progress",
}


def _finite(value: float) -> float | None:
    """Discard undefined samples before history, alerts or Qt receive them."""
    return float(value) if math.isfinite(value) else None


def _read_proc_name(pid: int) -> str:
    try:
        comm = Path(f"/proc/{pid}/comm").read_text(encoding="utf-8", errors="replace").strip()
        if comm:
            return comm
    except OSError:
        pass
    return f"pid:{pid}"


def _gpu_hwmon_index(gpu_id: str) -> int | None:
    hw_dir = Path("/sys/bus/pci/devices") / gpu_id / "hwmon"
    if not hw_dir.is_dir():
        return None
    for p in sorted(hw_dir.glob("hwmon*")):
        if p.name.startswith("hwmon") and p.name[5:].isdigit():
            return int(p.name[5:])
    return None


class TelemetryHistory:
    """Bounded ring-buffer history for sparklines (prevents unbounded memory growth)."""

    def __init__(self, maxlen: int = 60) -> None:
        self.maxlen = maxlen
        self.cpu_usage: deque[float] = deque(maxlen=maxlen)
        self.cpu_temp: deque[float] = deque(maxlen=maxlen)
        self.ram_pct: deque[float] = deque(maxlen=maxlen)
        self.gpu_usage: dict[str, deque[float]] = {}
        self.gpu_temp: dict[str, deque[float]] = {}
        self.gpu_vram_pct: dict[str, deque[float]] = {}
        self.disk_busy: dict[str, deque[float]] = {}

    def set_maxlen(self, maxlen: int) -> None:
        if maxlen == self.maxlen:
            return
        self.maxlen = maxlen
        self.cpu_usage = deque(self.cpu_usage, maxlen=maxlen)
        self.cpu_temp = deque(self.cpu_temp, maxlen=maxlen)
        self.ram_pct = deque(self.ram_pct, maxlen=maxlen)
        for d in (self.gpu_usage, self.gpu_temp, self.gpu_vram_pct, self.disk_busy):
            for k in list(d.keys()):
                d[k] = deque(d[k], maxlen=maxlen)

    def push(self, snap: SystemSnapshot) -> None:
        if snap.cpu.total_usage_pct is not None:
            self.cpu_usage.append(snap.cpu.total_usage_pct)
        if snap.cpu.temp_c is not None:
            self.cpu_temp.append(snap.cpu.temp_c)
        if snap.memory.used_pct is not None:
            self.ram_pct.append(snap.memory.used_pct)

        active_gpus = {g.gpu_id for g in snap.gpus}
        for d in (self.gpu_usage, self.gpu_temp, self.gpu_vram_pct):
            for stale in set(d.keys()) - active_gpus:
                del d[stale]

        for g in snap.gpus:
            if g.utilization_pct is not None:
                self.gpu_usage.setdefault(g.gpu_id, deque(maxlen=self.maxlen)).append(
                    g.utilization_pct
                )
            if g.temp_c is not None:
                self.gpu_temp.setdefault(g.gpu_id, deque(maxlen=self.maxlen)).append(g.temp_c)
            if g.vram_total_bytes and g.vram_used_bytes is not None:
                pct = 100.0 * g.vram_used_bytes / g.vram_total_bytes
                self.gpu_vram_pct.setdefault(g.gpu_id, deque(maxlen=self.maxlen)).append(pct)

        active_disks = {d.disk_id for d in snap.disks}
        for stale in set(self.disk_busy.keys()) - active_disks:
            del self.disk_busy[stale]
        for disk in snap.disks:
            if not disk.io_stale and disk.busy_pct is not None:
                self.disk_busy.setdefault(disk.disk_id, deque(maxlen=self.maxlen)).append(
                    disk.busy_pct
                )


class TelemetryWorker(QtCore.QObject):
    """Runs inside dedicated QThread: owns MagpieClient + supplemental collectors."""

    stopped = Signal()
    snapshot_ready = Signal(object)
    smart_ready = Signal(str, object, str)  # disk_id, DiskSmartSnapshot | None, error_msg

    def __init__(
        self,
        interval_ms: int = 1000,
        slow_interval_ms: int = 5000,
        history_len: int = 60,
    ) -> None:
        super().__init__()
        self._interval_ms = max(500, interval_ms)
        self._slow_interval_ms = max(2000, slow_interval_ms)
        self._window_visible = True
        self._gpu_details: dict[str, bool] = {}
        self._default_gpu_details = True
        self._show_gpu_processes = False

        self._client: MagpieClient | None = None
        self._cpu_extra = CpuExtraCollector()
        self._gpu_extra = GpuExtraCollector()
        self.sessions = Sessions()
        self._disk_rows: list[DiskSnapshot] = []
        self._disk_extra = DiskExtraCollector()
        self._gpu_hwmon_cache: dict[str, int | None] = {}
        self._proc_name_cache: dict[int, tuple[float, str]] = {}
        self._last_fan_attempt: float | None = None
        self._cached_fans: list | None = None
        self._timer: QtCore.QTimer | None = None
        self._stopped = False

        self.history = TelemetryHistory(maxlen=history_len)

    @Slot()
    def start_worker(self) -> None:
        self._stopped = False
        try:
            self._client = MagpieClient(minimal_warmup=True)
            self._client.start(timeout_s=8.0)
        except Exception as exc:
            log.error("Failed to start Magpie on worker init: %s", exc)

        if self.thread().isInterruptionRequested():
            return
        self._timer = QtCore.QTimer(self)
        self._timer.setInterval(self._interval_ms)
        self._timer.timeout.connect(self._poll_once)
        self._timer.start()
        self._poll_once()

    @Slot()
    def stop_worker(self) -> None:
        self._stopped = True
        if self._timer is not None:
            self._timer.stop()
        try:
            if self._client is not None:
                self._client.stop()
        except Exception:
            log.exception("Failed to stop Magpie")
        finally:
            self._client = None
            self.stopped.emit()

    @Slot(int)
    def set_interval_ms(self, interval_ms: int) -> None:
        self._interval_ms = max(500, min(10000, interval_ms))
        if self._timer is not None:
            self._timer.setInterval(self._interval_ms)

    @Slot(bool, object, bool, bool)
    def set_view_flags(
        self,
        window_visible: bool,
        gpu_details: dict[str, bool],
        default_gpu_details: bool,
        show_gpu_processes: bool,
    ) -> None:
        self._window_visible = window_visible
        self._gpu_details = dict(gpu_details)
        self._default_gpu_details = default_gpu_details
        self._show_gpu_processes = show_gpu_processes

    @Slot(str)
    def fetch_disk_smart(self, disk_id: str) -> None:
        if self._stopped or self._client is None:
            self.smart_ready.emit(disk_id, None, "unavailable")
            return
        try:
            raw = self._client.get_disk_smart(disk_id)
            if raw is None:
                self.smart_ready.emit(disk_id, None, "no_data")
                return
            iface = "NVMe" if raw.WhichOneof("data") == "nvme" else "ATA"
            test_res = (
                _SMART_RESULT_NAMES.get(raw.test_result, f"Code {raw.test_result}")
                if raw.HasField("test_result")
                else None
            )
            snap = DiskSmartSnapshot(
                disk_id=disk_id,
                interface=iface,
                test_result=test_res,
                powered_on_hours=raw.powered_on_seconds / 3600.0,
            )
            if iface == "NVMe":
                nv = raw.nvme
                snap.percent_used = nv.percent_used if nv.HasField("percent_used") else None
                snap.avail_spare = nv.avail_spare if nv.HasField("avail_spare") else None
                snap.media_errors = nv.media_errors if nv.HasField("media_errors") else None
                snap.unsafe_shutdowns = (
                    nv.unsafe_shutdowns if nv.HasField("unsafe_shutdowns") else None
                )
                snap.power_cycles = nv.power_cycles if nv.HasField("power_cycles") else None
                snap.total_read_bytes = (
                    nv.total_data_read if nv.HasField("total_data_read") else None
                )
                snap.total_written_bytes = (
                    nv.total_data_written if nv.HasField("total_data_written") else None
                )
            elif raw.WhichOneof("data") == "ata":
                for attr in raw.ata.attributes:
                    snap.ata_attributes.append(
                        (attr.id, attr.name, attr.value, attr.worst, attr.threshold, attr.pretty, attr.pretty_unit)
                    )
            self.smart_ready.emit(disk_id, snap, "")
        except Exception as exc:
            log.warning("SMART request failed: %s", exc)
            self.smart_ready.emit(disk_id, None, "read_error")

    def _get_proc_name(self, pid: int, now: float) -> str:
        cached = self._proc_name_cache.get(pid)
        if cached and (now - cached[0]) < 15.0:
            return cached[1]
        name = _read_proc_name(pid)
        self._proc_name_cache[pid] = (now, name)
        if len(self._proc_name_cache) > 512:
            cutoff = now - 30.0
            self._proc_name_cache = {
                k: v for k, v in self._proc_name_cache.items() if v[0] >= cutoff
            }
        return name

    @Slot(object, object)
    def reset_statistics(self, key, barrier):
        self.sessions.reset(key, barrier)

    @Slot()
    def _poll_once(self) -> None:
        if self._stopped:
            return

        now = time.monotonic()
        if self._client is None:
            try:
                self._client = MagpieClient(minimal_warmup=True)
                self._client.start(timeout_s=8.0)
            except Exception as exc:
                snap = SystemSnapshot(
                    timestamp=now,
                    cpu=CpuSnapshot(),
                    gpus=[],
                    memory=MemorySnapshot(),
                    disks=[],
                    magpie_error="missing" if isinstance(exc, FileNotFoundError) else str(exc),
                )
                self.snapshot_ready.emit(snap)
                return

        include_cpu_details = self._window_visible

        magpie_error: str | None = None
        try:
            m_cpu = self._client.get_cpu()
            m_gpus = self._client.get_gpus()
            m_mem = self._client.get_memory()
            m_disks = self._client.get_disks()
        except MagpieError as exc:
            self.sessions.interrupt()
            self._gpu_extra.reset_missing_baselines(())
            log.debug("Magpie telemetry failed: %s", exc)
            magpie_error = str(exc)
            snap = SystemSnapshot(
                timestamp=now,
                cpu=CpuSnapshot(),
                gpus=[],
                memory=MemorySnapshot(),
                disks=[],
                magpie_pid=self._client.pid,
                magpie_restarts=self._client.restart_count,
                magpie_error=magpie_error,
            )
            self.snapshot_ready.emit(snap)
            return

        # ── CPU ──────────────────────────────────────────────────────────
        cpu_extra = self._cpu_extra.collect(include_details=include_cpu_details)
        cpu = CpuSnapshot(
            name=m_cpu.name if m_cpu.HasField("name") else "Unknown CPU",
            total_usage_pct=_finite(m_cpu.total_usage_percent),
            kernel_usage_pct=_finite(m_cpu.kernel_usage_percent),
            core_usage_pct=[_finite(v) for v in m_cpu.core_usage_percent],
            freq_mhz=_finite(m_cpu.current_frequency_mhz),
            core_freqs_mhz=cpu_extra.core_freqs_mhz,
            temp_c=_finite(m_cpu.temperature_celsius)
            if m_cpu.HasField("temperature_celsius")
            else None,
            core_temps_c=cpu_extra.core_temps_c,
            power_w=_finite(m_cpu.power_draw_w) if m_cpu.HasField("power_draw_w") else None,
            voltage_v=cpu_extra.voltage_v,
            governor=m_cpu.frequency_governor
            if m_cpu.HasField("frequency_governor")
            else None,
            driver=m_cpu.frequency_driver if m_cpu.HasField("frequency_driver") else None,
            throttling_active=cpu_extra.throttling_active,
            throttle_summary=cpu_extra.throttle_summary,
        )

        # No attempt yet, failed attempt (None), and successful empty list are distinct.
        refresh_fans = self._window_visible and (
            self._last_fan_attempt is None
            or (now - self._last_fan_attempt) * 1000 >= self._slow_interval_ms
        )
        if refresh_fans:
            self._last_fan_attempt = now
            try:
                self._cached_fans = self._client.get_fans()
            except (MagpieError, OSError) as exc:
                log.debug("Fan telemetry failed: %s", exc)
                self._cached_fans = None

        # Map Magpie fans by hwmon_index
        fans_by_hwmon: dict[int, tuple[float | None, float | None]] = {}
        for f in self._cached_fans or ():
            pwm = _finite(f.pwm_percent) if f.HasField("pwm_percent") else None
            fans_by_hwmon.setdefault(f.hwmon_index, (_finite(f.rpm), pwm))

        # ── GPUs ─────────────────────────────────────────────────────────
        gpus: list[GpuSnapshot] = []
        self._gpu_extra.reset_missing_baselines(m_gpus)
        for gid in sorted(m_gpus.keys()):
            mg = m_gpus[gid]
            if gid not in self._gpu_hwmon_cache or (refresh_fans and self._gpu_hwmon_cache[gid] is None):
                self._gpu_hwmon_cache[gid] = _gpu_hwmon_index(gid)
            hw_idx = self._gpu_hwmon_cache[gid]
            details = self._window_visible and self._gpu_details.get(gid, self._default_gpu_details)
            util_pct = _finite(mg.utilization_percent) if mg.HasField("utilization_percent") else None
            clock = _finite(mg.clock_speed_mhz) if mg.HasField("clock_speed_mhz") else None
            fan_rpm, fan_pwm = fans_by_hwmon.get(hw_idx, (None, None)) if hw_idx is not None else (None, None)
            if mg.HasField("fan_speed_percent"):
                gpu_pwm = _finite(mg.fan_speed_percent)
                if gpu_pwm is not None:
                    fan_pwm = gpu_pwm
            g_extra = self._gpu_extra.collect(
                gid,
                include_details=details,
                need_gtt=self._window_visible and not (
                    mg.HasField("total_shared_memory") and mg.HasField("used_shared_memory")
                ),
                need_clock=self._window_visible and clock is None,
                need_load=self._window_visible and util_pct is None,
                need_rpm=fan_rpm is None,
                need_pwm=fan_pwm is None,
            )
            if util_pct is None:
                util_pct = g_extra.utilization_pct
            power_card = _finite(mg.power_draw_watts) if mg.HasField("power_draw_watts") else None
            if power_card is None:
                power_card = g_extra.power_card_w
            if fan_rpm is None:
                fan_rpm = g_extra.fan_rpm
            if fan_pwm is None:
                fan_pwm = g_extra.fan_pwm_pct

            max_pcie_gen = (
                int(mg.max_pcie_gen) if mg.HasField("max_pcie_gen") else g_extra.max_pcie_gen
            )
            max_pcie_lanes = (
                int(mg.max_pcie_lanes)
                if mg.HasField("max_pcie_lanes")
                else g_extra.max_pcie_lanes
            )

            gtt_total = (
                int(mg.total_shared_memory)
                if mg.HasField("total_shared_memory")
                else g_extra.gtt_total_bytes
            )
            gtt_used = (
                int(mg.used_shared_memory)
                if mg.HasField("used_shared_memory")
                else g_extra.gtt_used_bytes
            )

            ogl_ver = None
            if mg.HasField("opengl_version"):
                v = mg.opengl_version
                ogl_ver = f"{v.major}.{v.minor}"
            vk_ver = None
            if mg.HasField("vulkan_version"):
                v = mg.vulkan_version
                vk_ver = f"{v.major}.{v.minor}.{v.patch}" if v.HasField("patch") else f"{v.major}.{v.minor}"

            procs: list[GpuProcessInfo] = []
            if details and self._show_gpu_processes:
                for pid, mp in mg.processes.items():
                    pe = g_extra.proc_engines.get(pid, {})
                    gpu_p = (
                        _finite(mp.gpu_usage_percent)
                        if mp.HasField("gpu_usage_percent")
                        else pe.get("gpu")
                    )
                    enc_p = (
                        _finite(mp.encode_usage_percent)
                        if mp.HasField("encode_usage_percent")
                        else pe.get("enc")
                    )
                    dec_p = (
                        _finite(mp.decode_usage_percent)
                        if mp.HasField("decode_usage_percent")
                        else pe.get("dec")
                    )
                    procs.append(
                        GpuProcessInfo(
                            pid=int(pid),
                            name=self._get_proc_name(int(pid), now),
                            kind=_PROC_KIND_NAMES.get(mp.kind, "GPU")
                            if mp.HasField("kind")
                            else "GPU",
                            vram_bytes=int(mp.memory_usage_bytes)
                            if mp.HasField("memory_usage_bytes")
                            else None,
                            gpu_pct=gpu_p,
                            encode_pct=enc_p,
                            decode_pct=dec_p,
                        )
                    )
                procs.sort(
                    key=lambda p: (p.vram_bytes or 0, p.gpu_pct or 0.0),
                    reverse=True,
                )

            gpus.append(
                GpuSnapshot(
                    gpu_id=gid,
                    name=mg.device_name if mg.HasField("device_name") else f"GPU {gid}",
                    driver=g_extra.driver,
                    vendor_id=int(mg.vendor_id),
                    device_id=int(mg.device_id),
                    utilization_pct=util_pct,
                    render_pct=g_extra.render_pct,
                    compute_pct=g_extra.compute_pct,
                    video_pct=g_extra.video_pct,
                    copy_pct=g_extra.copy_pct,
                    encoder_pct=_finite(mg.encoder_percent)
                    if mg.HasField("encoder_percent")
                    else None,
                    decoder_pct=_finite(mg.decoder_percent)
                    if mg.HasField("decoder_percent")
                    else None,
                    vram_total_bytes=int(mg.total_memory)
                    if mg.HasField("total_memory")
                    else None,
                    vram_used_bytes=int(mg.used_memory)
                    if mg.HasField("used_memory")
                    else None,
                    gtt_total_bytes=gtt_total,
                    gtt_used_bytes=gtt_used,
                    temp_c=_finite(mg.temperature_c) if mg.HasField("temperature_c") else None,
                    vram_temp_c=g_extra.vram_temp_c,
                    mctrl_temp_c=g_extra.mctrl_temp_c,
                    pcie_temp_c=g_extra.pcie_temp_c,
                    vram_ch_max_temp_c=g_extra.vram_ch_max_temp_c,
                    power_card_w=power_card,
                    power_chip_w=g_extra.power_chip_w,
                    power_max_w=_finite(mg.max_power_draw_watts)
                    if mg.HasField("max_power_draw_watts")
                    else None,
                    voltage_v=g_extra.voltage_v,
                    clock_mhz=clock if clock is not None else g_extra.gt0_clock_mhz,
                    clock_max_mhz=_finite(mg.max_clock_speed_mhz)
                    if mg.HasField("max_clock_speed_mhz")
                    else g_extra.gt0_max_mhz,
                    mem_clock_mhz=_finite(mg.memory_speed_mhz)
                    if mg.HasField("memory_speed_mhz")
                    else None,
                    mem_clock_max_mhz=_finite(mg.max_memory_speed_mhz)
                    if mg.HasField("max_memory_speed_mhz")
                    else None,
                    gt0_clock_mhz=g_extra.gt0_clock_mhz,
                    gt0_max_mhz=g_extra.gt0_max_mhz,
                    gt0_idle_state=g_extra.gt0_idle_state,
                    gt1_clock_mhz=g_extra.gt1_clock_mhz,
                    gt1_max_mhz=g_extra.gt1_max_mhz,
                    gt1_idle_state=g_extra.gt1_idle_state,
                    fan_rpm=fan_rpm,
                    fan_pwm_pct=fan_pwm,
                    pcie_gen=int(mg.pcie_gen) if mg.HasField("pcie_gen") else None,
                    pcie_lanes=int(mg.pcie_lanes) if mg.HasField("pcie_lanes") else None,
                    max_pcie_gen=max_pcie_gen,
                    max_pcie_lanes=max_pcie_lanes,
                    throttling_active=g_extra.throttling_active,
                    throttle_reasons=g_extra.throttle_reasons,
                    opengl_version=ogl_ver,
                    vulkan_version=vk_ver,
                    processes=procs,
                )
            )

        # ── Memory (bytes directly from Magpie; no double counting) ───────
        total_b = int(m_mem.mem_total)
        avail_b = int(m_mem.mem_available)
        used_b = max(0, total_b - avail_b) if total_b > 0 else None
        used_pct = (100.0 * used_b / total_b) if (total_b > 0 and used_b is not None) else None
        swap_total = int(m_mem.swap_total)
        swap_free = int(m_mem.swap_free)
        memory = MemorySnapshot(
            total_bytes=total_b if total_b > 0 else None,
            available_bytes=avail_b if total_b > 0 else None,
            used_bytes=used_b,
            used_pct=used_pct,
            cached_bytes=int(m_mem.cached),
            buffers_bytes=int(m_mem.buffers),
            swap_total_bytes=swap_total,
            swap_used_bytes=max(0, swap_total - swap_free),
            swap_free_bytes=swap_free,
            zram_orig_bytes=int(m_mem.zram_orig_size),
            zram_compr_bytes=int(m_mem.zram_compr_size),
            zram_mem_used_bytes=int(m_mem.zram_mem_used),
        )

        # ── Disks ────────────────────────────────────────────────────────
        listing = getattr(m_disks, "listing", None)
        old_names = self.sessions.names.copy()
        fresh = self.sessions.update(listing, self._interval_ms)
        for name, key in old_names.items():
            if self.sessions.names.get(name) != key:
                self.history.disk_busy.pop(name, None)
        disks: list[DiskSnapshot] = []
        if not fresh:
            disks = [replace(row, statistics=self.sessions.view(row.disk_id), io_stale=True)
                     for row in self._disk_rows]
        for md in sorted(m_disks if fresh else (), key=lambda x: (not x.is_system, x.id)):
            temp_c = (
                (md.temperature_milli_k / 1000.0) - 273.15
                if md.HasField("temperature_milli_k") and md.temperature_milli_k > 0
                else None
            )
            d_extra = self._disk_extra.collect(md.id)
            kind_str = (
                _DISK_KIND_NAMES.get(md.kind, "Unknown") if md.HasField("kind") else "Unknown"
            )
            smart_if = None
            if md.HasField("smart_interface"):
                smart_if = "NVMe" if md.smart_interface == disks_pb2.SMARTInterface.NVMe else "ATA"

            rates = not md.HasField("io_sample") or (
                md.io_sample.valid and md.io_sample.rates_valid
            )
            disks.append(
                DiskSnapshot(
                    disk_id=md.id,
                    statistics=self.sessions.view(md.id),
                    model=md.model.strip() if md.HasField("model") and md.model.strip() else md.id,
                    kind=kind_str,
                    capacity_bytes=int(md.capacity_bytes) if md.capacity_bytes > 0 else None,
                    is_system=bool(md.is_system),
                    is_rotational=d_extra.is_rotational,
                    ejectable=bool(md.ejectable),
                    smart_interface=smart_if,
                    temp_c=temp_c,
                    busy_pct=_finite(md.busy_percent) if rates else None,
                    rx_bytes_ps=int(md.rx_speed_bytes_ps) if rates else None,
                    tx_bytes_ps=int(md.tx_speed_bytes_ps) if rates else None,
                    response_time_ms=_finite(md.response_time_ms) if rates else None,
                    serial_number=md.serial_number if md.HasField("serial_number") else None,
                    rotation_rate=int(md.rotation_rate)
                    if md.HasField("rotation_rate") and md.rotation_rate > 0
                    else None,
                )
            )

        snap = SystemSnapshot(
            timestamp=now,
            cpu=cpu,
            gpus=gpus,
            memory=memory,
            disks=disks,
            magpie_pid=self._client.pid,
            magpie_restarts=self._client.restart_count,
            magpie_error=magpie_error,
        )
        self._disk_rows = disks
        self.history.push(snap)
        self.snapshot_ready.emit(snap)
