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
        self.current: dict[str, tuple | None] = {}
        self.uncertain: set[str] = set()
        self.pending: dict[str, Request] = {}
        self.last: dict[str, DiskSmartSnapshot] = {}
        self.failed: set[str] = set()
        self.number = 0

    def sync(self, disks: list[DiskSnapshot], offline: bool) -> None:
        if offline:
            self.pending.clear()
            self.failed.update(self.last)
            self.uncertain.update(self.current)
            return
        current = {}
        stale = set()
        for disk in disks:
            key = disk.disk_id
            if key in current:  # ambiguous name
                current[key] = None
                continue
            current[key] = disk.generation or (
                None, disk.serial_number, disk.model, disk.capacity_bytes, disk.smart_interface
            )
            if disk.io_stale:
                stale.add(key)
                self.pending.pop(key, None)
                if key in self.last:
                    self.failed.add(key)
        for key, generation in self.current.items():
            # Legacy metadata cannot establish continuity across an outage.
            legacy_gap = generation and generation[0] is None and key in self.uncertain and key not in stale
            if current.get(key) != generation or generation is None or legacy_gap:
                self.pending.pop(key, None)
                self.last.pop(key, None)
                self.failed.discard(key)
        self.current = current
        self.uncertain = stale

    def begin(self, key: str) -> Request | None:
        generation = self.current.get(key)
        if generation is None or key in self.pending or key in self.uncertain:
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
    snap.partial = optional(raw, "partial")
    snap.source_changed = raw.source_changed
    snap.cache_empty = raw.cache_empty
    snap.attributes_available = optional(raw, "attributes_available")
    snap.unknown_status = raw.unknown_test_status[:64]
    snap.truncated = raw.truncated or len(raw.unknown_test_status) > 64
    if raw.HasField("powered_on_valid"):
        snap.powered_seconds = optional(raw, "powered_on_seconds") if raw.powered_on_valid else None
    if optional(raw, "updated_valid") is False or snap.source_changed:
        snap.updated = None
    if snap.test_result == "InProgress" and raw.test_remaining <= 100:
        snap.test_remaining = optional(raw, "test_remaining")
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
        snap.truncated |= len(nv.temp_sensors) > 8
        snap.sensors_indexed = nv.sensors_indexed
        snap.composite_kelvin = optional(nv, "composite_kelvin")
        if nv.HasField("critical_warning"):
            codes = nv.critical_warning.codes
            snap.truncated |= len(codes) > 32 or any(len(c) > 64 for c in codes[:32])
            snap.warnings = tuple(c[:64] for c in codes[:32])
    else:
        for field in ("supported", "enabled", "failing", "bad_sectors",
                      "attributes_failing", "attributes_failed_in_the_past"):
            setattr(snap, field, optional(raw.ata, field))
        rows = raw.ata.attributes
        snap.truncated |= len(rows) > 256
        for a in rows[:256]:
            snap.truncated |= len(a.name) > 128
            snap.ata_attributes.append(AtaAttribute(
                optional(a, "id"), a.name[:128], optional(a, "flags"),
                optional(a, "value"), optional(a, "worst"), optional(a, "threshold"),
                optional(a, "pretty"), optional(a, "pretty_unit")))
    return snap
