"""Block queue metadata only. Temperature comes from Magpie's disk snapshot."""

from dataclasses import dataclass
from pathlib import Path


@dataclass
class DiskExtraData:
    is_rotational: bool | None = None


class DiskExtraCollector:
    def collect(self, disk_id: str) -> DiskExtraData:
        if not disk_id or "/" in disk_id or disk_id in (".", ".."):
            return DiskExtraData()
        try:
            value = (Path("/sys/block") / disk_id / "queue" / "rotational").read_text(
                encoding="ascii"
            ).strip()
        except (OSError, UnicodeError):
            return DiskExtraData()
        return DiskExtraData(is_rotational={"0": False, "1": True}.get(value))
