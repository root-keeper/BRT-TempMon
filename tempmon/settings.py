"""XDG-compliant persistent user settings for TempMon."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path

from tempmon.write_detector import Limits, PROFILES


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
            raw = json.loads(target.read_text(encoding="utf-8"))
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
            elif isinstance(val, type(data[key])):
                data[key] = val
            elif isinstance(data[key], float) and isinstance(val, int):
                data[key] = float(val)

        # Clamp bounds safely
        data["update_interval_ms"] = max(500, min(10000, int(data["update_interval_ms"])))
        data["slow_interval_ms"] = max(2000, min(60000, int(data["slow_interval_ms"])))
        data["history_length"] = max(20, min(300, int(data["history_length"])))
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
        tmp = target.with_suffix(".tmp")
        data = asdict(self)
        # Ordinary section toggles should not add detector defaults to older files.
        if self.write_mode == "off" and self.write_profile == "normal" and not self.write_limits:
            for field_name in ("write_mode", "write_profile", "write_limits"):
                del data[field_name]
        tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        tmp.replace(target)
