"""Manual SMART requests and bounded, generation-scoped RAM snapshots."""
from dataclasses import dataclass
import time

from tempmon.models import AtaAttribute, DiskSmartSnapshot, DiskSnapshot
from tempmon.proto.disks_pb2 import SmartData


@dataclass(frozen=True)
class Request:
    disk_id: str
    generation: tuple
    number: int


class SmartCache:
    def __init__(self):
        self.current = {}
        self.pending = {}
        self.last = {}
        self.failed = set()
        self.number = 0

    def sync(self, disks: list[DiskSnapshot], offline: bool) -> None:
        if offline:
            self.pending.clear()
            self.failed.update(self.last)
            return
        current = {}
        for disk in disks:
            key = disk.disk_id
            if key in current:  # ambiguous name
                current[key] = None
                continue
            current[key] = disk.generation or (
                None, disk.serial_number, disk.model, disk.capacity_bytes, disk.smart_interface
            )
            if disk.io_stale:
                self.pending.pop(key, None)
                if key in self.last:
                    self.failed.add(key)
        for key, generation in self.current.items():
            if current.get(key) != generation or generation is None:
                self.pending.pop(key, None)
                self.last.pop(key, None)
                self.failed.discard(key)
        self.current = current

    def begin(self, key: str) -> Request | None:
        generation = self.current.get(key)
        if generation is None or key in self.pending:
            return None
        self.number += 1
        self.pending[key] = Request(key, generation, self.number)
        return self.pending[key]

    def accept(self, request: Request, data: DiskSmartSnapshot | None) -> bool:
        key = request.disk_id
        if self.pending.get(key) != request or self.current.get(key) != request.generation:
            return False
        del self.pending[key]
        if data is None:
            self.failed.add(key)
        else:
            self.last[key] = data
            self.failed.discard(key)
        return True


def optional(message, name):
    return getattr(message, name) if message.HasField(name) else None


def decode(key: str, raw: SmartData) -> DiskSmartSnapshot | None:
    branch = raw.WhichOneof("data")
    if branch is None:
        return None
    status = optional(raw, "test_result")
    snap = DiskSmartSnapshot(
        key, "NVMe" if branch == "nvme" else "ATA",
        received=int(time.time()), updated=optional(raw, "last_update_time") or None,
        powered_seconds=optional(raw, "powered_on_seconds") or None,
        test_result=SmartData.TestResult.Name(status) if status is not None else None,
    )
    if branch == "nvme":
        nv = raw.nvme
        for field in ("avail_spare", "spare_thresh", "percent_used", "media_errors",
                      "unsafe_shutdowns", "power_cycles", "ctrl_busy_minutes",
                      "num_err_log_entries", "warn_composite_temp_thresh",
                      "crit_composite_temp_thresh", "warn_composite_temp_time",
                      "crit_composite_temp_time"):
            setattr(snap, field, optional(nv, field))
        snap.total_read_bytes = optional(nv, "total_data_read")
        snap.total_written_bytes = optional(nv, "total_data_written")
        snap.sensors = tuple(nv.temp_sensors[:8])
        snap.truncated = len(nv.temp_sensors) > 8
    else:
        rows = raw.ata.attributes
        snap.truncated = len(rows) > 256
        for a in rows[:256]:
            snap.truncated |= len(a.name) > 128
            snap.ata_attributes.append(AtaAttribute(
                optional(a, "id"), a.name[:128], optional(a, "flags"),
                optional(a, "value"), optional(a, "worst"), optional(a, "threshold"),
                optional(a, "pretty"), optional(a, "pretty_unit")))
    return snap
