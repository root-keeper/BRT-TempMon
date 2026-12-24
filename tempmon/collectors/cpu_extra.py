"""Supplemental CPU telemetry absent from Magpie (per-core temps/freqs, voltage, throttling)."""

from __future__ import annotations

import glob
import math
from dataclasses import dataclass, field
from pathlib import Path


def _read_text(path: Path | str) -> str | None:
    try:
        return Path(path).read_text(encoding="utf-8").strip()
    except OSError:
        return None


def _read_float(path: Path | str, scale: float = 1.0) -> float | None:
    raw = _read_text(path)
    if raw is None:
        return None
    try:
        value = float(raw) * scale
        return value if math.isfinite(value) else None
    except ValueError:
        return None


def _read_int(path: Path | str) -> int | None:
    raw = _read_text(path)
    if raw is None:
        return None
    try:
        return int(raw)
    except ValueError:
        return None


@dataclass
class CpuExtraData:
    core_temps_c: dict[str, float] = field(default_factory=dict)
    core_freqs_mhz: list[float | None] = field(default_factory=list)
    voltage_v: float | None = None
    throttling_active: bool | None = None
    throttle_summary: str | None = None


class CpuExtraCollector:
    """Reads per-core temperatures, per-core frequencies, voltage (if exposed), and throttling."""

    def __init__(self) -> None:
        self._hwmon_dir = self._find_cpu_hwmon()
        self._prev_throttle_totals: dict[str, int] = {}
        self._has_throttle = bool(
            glob.glob("/sys/devices/system/cpu/cpu0/thermal_throttle/*_count")
        )

    @staticmethod
    def _find_cpu_hwmon() -> Path | None:
        preferred = ("coretemp", "k10temp", "zenpower", "fam15h_power")
        by_name: dict[str, Path] = {}
        for p in sorted(Path("/sys/class/hwmon").glob("hwmon*")):
            name = (_read_text(p / "name") or "").lower()
            if name in preferred and name not in by_name:
                by_name[name] = p
        for name in preferred:
            if name in by_name:
                return by_name[name]
        return None

    def _read_core_temps(self) -> dict[str, float]:
        temps: dict[str, float] = {}
        if not self._hwmon_dir:
            return temps
        for lbl_path in sorted(self._hwmon_dir.glob("temp*_label")):
            label = _read_text(lbl_path)
            if not label:
                continue
            if label.startswith("Core ") or label.startswith("Tccd"):
                inp = lbl_path.with_name(lbl_path.name.replace("_label", "_input"))
                val = _read_float(inp, scale=0.001)
                if val is not None:
                    temps[label] = val
        return temps

    def _read_core_freqs(self) -> list[float | None]:
        cpu_dirs = sorted(
            Path("/sys/devices/system/cpu").glob("cpu[0-9]*"),
            key=lambda p: int(p.name[3:]),
        )
        freqs: list[float | None] = []
        for cpu_dir in cpu_dirs:
            fpath = cpu_dir / "cpufreq" / "scaling_cur_freq"
            if fpath.exists():
                freqs.append(_read_float(fpath, scale=0.001))
        return freqs

    def _read_voltage(self) -> float | None:
        if not self._hwmon_dir:
            return None
        for lbl_path in sorted(self._hwmon_dir.glob("in*_label")):
            label = (_read_text(lbl_path) or "").lower()
            if any(tok in label for tok in ("vcore", "core", "cpu", "svi")):
                inp = lbl_path.with_name(lbl_path.name.replace("_label", "_input"))
                val = _read_float(inp, scale=0.001)
                if val is not None:
                    return val
        return None

    def _read_throttling(self) -> tuple[bool | None, str | None]:
        if not self._has_throttle:
            return None, None

        totals: dict[str, int] = {
            "core_thermal": 0,
            "pkg_thermal": 0,
            "core_power": 0,
            "pkg_power": 0,
        }
        mapping = {
            "core_throttle_count": "core_thermal",
            "package_throttle_count": "pkg_thermal",
            "core_power_limit_count": "core_power",
            "package_power_limit_count": "pkg_power",
        }
        for cpu_dir in Path("/sys/devices/system/cpu").glob("cpu[0-9]*"):
            tt = cpu_dir / "thermal_throttle"
            if not tt.is_dir():
                continue
            for fname, key in mapping.items():
                val = _read_int(tt / fname)
                if val is not None:
                    if key.startswith("pkg_"):
                        totals[key] = max(totals[key], val)
                    else:
                        totals[key] += val

        active_reasons: list[str] = []
        if self._prev_throttle_totals:
            for key, cur in totals.items():
                if cur > self._prev_throttle_totals.get(key, cur):
                    active_reasons.append(key)
        self._prev_throttle_totals = totals

        if active_reasons:
            return True, "Active: " + ", ".join(active_reasons)
        total_events = sum(totals.values())
        if total_events > 0:
            parts = [f"{k}={v}" for k, v in totals.items() if v > 0]
            return False, "None now (hist: " + ", ".join(parts) + ")"
        return False, "None"

    def collect(self, include_details: bool = True) -> CpuExtraData:
        if not include_details:
            return CpuExtraData()
        active, summary = self._read_throttling()
        return CpuExtraData(
            core_temps_c=self._read_core_temps(),
            core_freqs_mhz=self._read_core_freqs(),
            voltage_v=self._read_voltage(),
            throttling_active=active,
            throttle_summary=summary,
        )
