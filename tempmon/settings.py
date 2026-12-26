"""XDG-compliant persistent user settings for TempMon."""

from __future__ import annotations

import json
import os
import tempfile
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path

from tempmon.write_detector import Limits, PROFILES


MAX_BYTES = 1024 * 1024
BOUNDS = {
    "cpu_crit_temp": (50, 110), "gpu_crit_temp": (50, 115), "ram_crit_pct": (50, 99),
    "alert_cooldown_s": (0, sys.float_info.max),
    "update_interval_ms": (500, 10000), "slow_interval_ms": (2000, 60000),
    "history_length": (20, 300),
}


def valid_number(key, value):
    low, high = BOUNDS[key]
    return (type(value) in (int, float) and low <= value <= high
            and (key not in ("update_interval_ms", "slow_interval_ms", "history_length")
                 or type(value) is int))


def resolve_limits(parent: Limits, overrides: dict) -> Limits:
    values = asdict(parent)
    if overrides.keys() - values.keys():
        raise ValueError("Unknown write setting")
    return Limits(**(values | overrides))


def config_file_path() -> Path:
    cfg_home = Path(os.environ.get("XDG_CONFIG_HOME") or (Path.home() / ".config"))
    return cfg_home / "tempmon" / "config.json"


@dataclass
class TempMonSettings:
    update_interval_ms: int = 1000
    slow_interval_ms: int = 5000
    history_length: int = 60
    theme_mode: str = "auto"  # "auto" | "dark" | "light"
    close_to_tray: bool = True
    show_cpu: bool = True
    show_gpu: bool = True
    show_memory: bool = True
    show_disks: bool = True
    show_sparklines: bool = True
    show_gpu_processes: bool = False
    cpu_crit_temp: float = 85.0
    gpu_crit_temp: float = 85.0
    ram_crit_pct: float = 90.0
    alerts_enabled: bool = True
    alert_cooldown_s: float = 60.0
    expanded_sections: dict[str, bool] = field(
        default_factory=lambda: {
            "cpu": False,
            "gpu": True,
            "memory": False,
            "disks": False,
        }
    )

    language: str = "system"
    write_mode: str = "off"
    write_profile: str = "normal"
    write_limits: dict[str, float] = field(default_factory=dict)

    def effective_limits(self):
        return resolve_limits(PROFILES[self.write_profile], self.write_limits)

    @classmethod
    def load(cls, path: Path | None = None) -> "TempMonSettings":
        target = path or config_file_path()
        if not target.is_file():
            return cls()
        try:
            with target.open("rb") as stream:
                content = stream.read(MAX_BYTES + 1)
            if len(content) > MAX_BYTES:
                return cls()
            raw = json.loads(content.decode("utf-8"))
        except Exception:
            return cls()

        if not isinstance(raw, dict):
            return cls()
        defaults = cls()
        data = asdict(defaults)
        for key, val in raw.items():
            if key not in data:
                continue
            if key == "expanded_sections" and isinstance(val, dict):
                merged = dict(defaults.expanded_sections)
                for sk, sv in val.items():
                    if isinstance(sv, bool):
                        merged[str(sk)] = sv
                data[key] = merged
            elif key in BOUNDS:
                if valid_number(key, val):
                    data[key] = float(val) if isinstance(data[key], float) else val
            elif type(val) is type(data[key]):
                data[key] = val

        if data["theme_mode"] not in ("auto", "dark", "light"):
            data["theme_mode"] = "auto"
        if data["language"] not in ("system", "en", "ru"):
            data["language"] = "system"
        if data["write_mode"] not in ("off", "card", "alerts"):
            data["write_mode"] = "off"
        if data["write_profile"] not in PROFILES:
            data["write_profile"] = "normal"
        try:
            resolve_limits(PROFILES[data["write_profile"]], data["write_limits"])
        except ValueError:
            data["write_limits"] = {}
        return cls(**data)

    def save(self, path: Path | None = None) -> None:
        target = path or config_file_path()
        target.parent.mkdir(parents=True, exist_ok=True)
        for key in BOUNDS:
            if not valid_number(key, getattr(self, key)):
                raise ValueError(f"Invalid setting: {key}")
        self.effective_limits()
        data = asdict(self)
        # Ordinary section toggles should not add detector defaults to older files.
        if self.write_mode == "off" and self.write_profile == "normal" and not self.write_limits:
            for field_name in ("write_mode", "write_profile", "write_limits"):
                del data[field_name]
        payload = json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False).encode()
        if len(payload) > MAX_BYTES:
            raise ValueError("Settings exceed size limit")
        fd, tmp = tempfile.mkstemp(dir=target.parent, prefix=".config-")
        try:
            with os.fdopen(fd, "wb", buffering=0):
                if os.write(fd, payload) != len(payload):
                    raise OSError("Short settings write")
                os.fsync(fd)
            os.replace(tmp, target)
        finally:
            Path(tmp).unlink(missing_ok=True)
