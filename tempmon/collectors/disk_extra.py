"""Passive supplemental disk metadata (rotational flag & extra passive hwmon temps).

Strictly avoids waking sleeping rotational HDDs: never runs smartctl or ATA probe commands.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from pathlib import Path


def _read_text(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8").strip()
    except OSError:
        return None


def _read_float(path: Path, scale: float = 1.0) -> float | None:
    raw = _read_text(path)
    if raw is None:
        return None
    try:
        value = float(raw) * scale
        return value if math.isfinite(value) else None
    except ValueError:
        return None


@dataclass
class DiskExtraData:
    is_rotational: bool | None = None
    extra_temps_c: dict[str, float] = field(default_factory=dict)
    fallback_temp_c: float | None = None


class DiskExtraCollector:
    """Reads passive sysfs properties without touching ATA/SCSI standby state."""

    def collect(self, disk_id: str, need_temp_fallback: bool = False) -> DiskExtraData:
        block_dir = Path("/sys/block") / disk_id
        if not block_dir.exists():
            return DiskExtraData()

        rot_raw = _read_text(block_dir / "queue" / "rotational")
        is_rot = None if rot_raw is None else (rot_raw == "1")

        extra_temps: dict[str, float] = {}
        fallback_temp: float | None = None

        hw_dirs: list[Path] = []
        hw_sub = block_dir / "device" / "hwmon"
        if hw_sub.is_dir():
            hw_dirs.extend(sorted(p for p in hw_sub.glob("hwmon*") if p.is_dir()))
        hw_dirs.extend(sorted(p for p in (block_dir / "device").glob("hwmon[0-9]*") if p.is_dir()))

        for hw in hw_dirs:
            for inp in sorted(hw.glob("temp*_input")):
                val = _read_float(inp, scale=0.001)
                if val is None:
                    continue
                lbl_path = inp.with_name(inp.name.replace("_input", "_label"))
                lbl = _read_text(lbl_path) or inp.stem.replace("_input", "")
                extra_temps[lbl] = val
                if fallback_temp is None and need_temp_fallback:
                    fallback_temp = val

        return DiskExtraData(
            is_rotational=is_rot,
            extra_temps_c=extra_temps,
            fallback_temp_c=fallback_temp,
        )
