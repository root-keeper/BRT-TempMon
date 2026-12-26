"""Typed telemetry snapshots and N/A-preserving formatters."""

from __future__ import annotations

from dataclasses import dataclass, field

from tempmon.write_detector import Observation
from tempmon.disk_stats import Statistics
from tempmon.i18n import tr


def fmt_temp(val: float | None, decimals: int = 0) -> str:
    if val is None:
        return tr("N/A")
    return f"{val:.{decimals}f}°C"


def fmt_pct(val: float | None, decimals: int = 0) -> str:
    if val is None:
        return tr("N/A")
    return f"{val:.{decimals}f}%"


def fmt_watts(val: float | None, decimals: int = 1) -> str:
    if val is None:
        return tr("N/A")
    return f"{val:.{decimals}f} W"


def fmt_freq_mhz(val: float | None, as_ghz: bool = False) -> str:
    if val is None:
        return tr("N/A")
    if as_ghz:
        return f"{val / 1000.0:.2f} GHz"
    return f"{val:.0f} MHz"


def fmt_volts(val: float | None) -> str:
    if val is None:
        return tr("N/A")
    return f"{val:.3f} V"


def fmt_bytes(val: int | float | None, precision: int = 2) -> str:
    if val is None:
        return tr("N/A")
    num = float(val)
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if abs(num) < 1024.0 or unit == "TiB":
            if unit in ("B", "KiB"):
                return f"{num:.0f} {unit}"
            return f"{num:.{precision}f} {unit}"
        num /= 1024.0
    return f"{num:.{precision}f} TiB"


def fmt_rate(bytes_per_sec: float | int | None) -> str:
    if bytes_per_sec is None:
        return tr("N/A")
    num = float(bytes_per_sec)
    for unit in ("B/s", "KiB/s", "MiB/s", "GiB/s"):
        if num < 1024.0 or unit == "GiB/s":
            if unit == "B/s":
                return f"{num:.0f} {unit}"
            return f"{num:.1f} {unit}"
        num /= 1024.0
    return f"{num:.1f} GiB/s"


@dataclass
class CpuSnapshot:
    name: str = "Unknown CPU"
    total_usage_pct: float | None = None
    kernel_usage_pct: float | None = None
    core_usage_pct: list[float | None] = field(default_factory=list)
    freq_mhz: float | None = None
    core_freqs_mhz: list[float | None] = field(default_factory=list)
    temp_c: float | None = None
    core_temps_c: dict[str, float] = field(default_factory=dict)
    power_w: float | None = None
    voltage_v: float | None = None
    governor: str | None = None
    driver: str | None = None
    throttling_active: bool | None = None
    throttle_summary: str | None = None


@dataclass
class GpuProcessInfo:
    pid: int
    name: str
    kind: str
    vram_bytes: int | None = None
    gpu_pct: float | None = None
    encode_pct: float | None = None
    decode_pct: float | None = None


@dataclass
class GpuSnapshot:
    gpu_id: str
    name: str = "Unknown GPU"
    driver: str | None = None
    vendor_id: int = 0
    device_id: int = 0

    utilization_pct: float | None = None
    render_pct: float | None = None
    compute_pct: float | None = None
    video_pct: float | None = None
    copy_pct: float | None = None
    encoder_pct: float | None = None
    decoder_pct: float | None = None

    vram_total_bytes: int | None = None
    vram_used_bytes: int | None = None
    gtt_total_bytes: int | None = None
    gtt_used_bytes: int | None = None

    temp_c: float | None = None
    vram_temp_c: float | None = None
    mctrl_temp_c: float | None = None
    pcie_temp_c: float | None = None
    vram_ch_max_temp_c: float | None = None

    power_card_w: float | None = None
    power_chip_w: float | None = None
    power_max_w: float | None = None
    voltage_v: float | None = None

    clock_mhz: float | None = None
    clock_max_mhz: float | None = None
    mem_clock_mhz: float | None = None
    mem_clock_max_mhz: float | None = None
    gt0_clock_mhz: float | None = None
    gt0_max_mhz: float | None = None
    gt0_idle_state: str | None = None
    gt1_clock_mhz: float | None = None
    gt1_max_mhz: float | None = None
    gt1_idle_state: str | None = None

    fan_rpm: float | None = None
    fan_pwm_pct: float | None = None

    pcie_gen: int | None = None
    pcie_lanes: int | None = None
    max_pcie_gen: int | None = None
    max_pcie_lanes: int | None = None

    throttling_active: bool | None = None
    throttle_reasons: str | None = None

    opengl_version: str | None = None
    vulkan_version: str | None = None
    processes: list[GpuProcessInfo] = field(default_factory=list)


@dataclass
class MemorySnapshot:
    total_bytes: int | None = None
    available_bytes: int | None = None
    used_bytes: int | None = None
    used_pct: float | None = None
    cached_bytes: int | None = None
    buffers_bytes: int | None = None
    swap_total_bytes: int | None = None
    swap_used_bytes: int | None = None
    swap_free_bytes: int | None = None
    zram_orig_bytes: int | None = None
    zram_compr_bytes: int | None = None
    zram_mem_used_bytes: int | None = None


@dataclass
class DiskSnapshot:
    disk_id: str
    model: str = "Unknown Disk"
    kind: str = "Unknown"
    capacity_bytes: int | None = None
    is_system: bool = False
    is_rotational: bool | None = None
    ejectable: bool = False
    smart_interface: str | None = None
    temp_c: float | None = None
    extra_temps_c: dict[str, float] = field(default_factory=dict)
    busy_pct: float | None = None
    rx_bytes_ps: int | None = None
    tx_bytes_ps: int | None = None
    response_time_ms: float | None = None
    serial_number: str | None = None
    rotation_rate: int | None = None
    power_state: str | None = None
    statistics: Statistics | None = None
    writes: Observation | None = None
    io_stale: bool = False
    generation: tuple | None = None


@dataclass(frozen=True)
class AtaAttribute:
    id: int | None
    name: str
    flags: int | None
    value: int | None
    worst: int | None
    threshold: int | None
    pretty: int | None
    unit: int | None


@dataclass
class DiskSmartSnapshot:
    disk_id: str
    interface: str
    test_result: str | None = None
    received: int = 0
    updated: int | None = None
    powered_seconds: int | None = None
    spare_thresh: int | None = None
    ctrl_busy_minutes: int | None = None
    num_err_log_entries: int | None = None
    warn_composite_temp_thresh: int | None = None
    crit_composite_temp_thresh: int | None = None
    warn_composite_temp_time: int | None = None
    crit_composite_temp_time: int | None = None
    sensors: tuple[int, ...] = ()
    truncated: bool = False
    partial: bool | None = None
    source_changed: bool = False
    cache_empty: bool = False
    attributes_available: bool | None = None
    unknown_status: str = ""
    test_remaining: int | None = None
    warnings: tuple[str, ...] | None = None
    composite_kelvin: int | None = None
    sensors_indexed: bool = False
    supported: bool | None = None
    enabled: bool | None = None
    failing: bool | None = None
    bad_sectors: int | None = None
    attributes_failing: int | None = None
    attributes_failed_in_the_past: int | None = None
    percent_used: int | None = None
    avail_spare: int | None = None
    media_errors: int | None = None
    unsafe_shutdowns: int | None = None
    power_cycles: int | None = None
    total_read_bytes: int | None = None
    total_written_bytes: int | None = None
    ata_attributes: list[AtaAttribute] = field(default_factory=list)


@dataclass
class SystemSnapshot:
    timestamp: float
    cpu: CpuSnapshot
    gpus: list[GpuSnapshot]
    memory: MemorySnapshot
    disks: list[DiskSnapshot]
    magpie_pid: int | None = None
    magpie_restarts: int = 0
    magpie_error: str | None = None
