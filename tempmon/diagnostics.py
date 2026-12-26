"""One-way projection of RAM snapshots onto the public storage JSON schema."""
from datetime import datetime, timezone
import json
import math
import re

from tempmon import __version__
from tempmon.models import DiskSnapshot, SystemSnapshot
from tempmon.proto.disks_pb2 import SmartData
from tempmon.settings import TempMonSettings, resolve_limits
from tempmon.smart import SmartCache
from tempmon.write_detector import PROFILES

# Never pass through arbitrary firmware text, even when it looks printable.
_MODEL = re.compile(
    r"(?:(?:Samsung SSD (?:850|860|870|960|970|980|990) (?:EVO|PRO|QVO)(?: Plus)?"
    r"|WD_(?:BLACK|BLUE) SN(?:570|580|770|850X)|Crucial (?:MX500|BX500|P3|P5)) "
    r"(?:120GB|128GB|240GB|250GB|256GB|480GB|500GB|512GB|1TB|2TB|4TB|8TB))"
)
_KINDS = ("HDD", "SSD", "NVMe", "eMMC", "SD", "iSCSI", "Floppy", "Optical", "USB")
_WARNINGS = ("spare", "temperature", "degraded", "readonly", "volatile_mem", "pmr_readonly")


def _choice(value, choices):
    return value if type(value) is str and value in choices else None


def _number(value):
    if type(value) is int:
        return str(value) if abs(value) >= 2**53 else value
    if type(value) is float and math.isfinite(value):
        return value
    return None


def _count(value, minimum=0, maximum=None):
    if type(value) is int and value >= minimum and (maximum is None or value <= maximum):
        return _number(value)
    return None


def _flag(value):
    return value if type(value) is bool else None


def _age(now, then):
    if type(then) in (float, int) and 0 <= then <= now:
        return _number(round(now - then, 3))
    return None


def _statistics(s, stale):
    if not s:
        return {"state": "unavailable"}
    state = "unavailable" if s.kernel is None else "stale" if stale or s.stale else "valid"
    result = {
        "state": state, "elapsed_ns": _count(s.elapsed), "covered_ns": _count(s.covered),
        "busy_covered_ns": _count(s.busy_covered), "gaps": _count(s.gaps),
        "busy_clipped_intervals": _count(s.clipped),
        "busy_average_pct": _number(s.busy_avg), "busy_maximum_pct": _number(s.busy_max),
    }
    for i, direction in enumerate(("read", "write")):
        result[direction] = {
            "session_bytes": _count(s.session[i]) if s.session else None,
            "kernel_bytes": _count(s.kernel[i]) if s.kernel else None,
            "minimum_bytes_per_s": _number(s.minimum[i]) if s.minimum else None,
            "average_bytes_per_s": _number(s.average[i]) if s.average else None,
            "maximum_bytes_per_s": _number(s.maximum[i]) if s.maximum else None,
        }
    return result


def _ata(a):
    # No names, raw or vendor-defined pretty values.
    return {"id": _count(a.id, 1, 255), "flags": _count(a.flags, 0, 65535),
            "value": _count(a.value, 0, 255), "worst": _count(a.worst, 0, 255),
            "threshold": _count(a.threshold, 0, 255)}


def _smart(disk, cache, now, stale):
    key = disk.disk_id
    failed = key in cache.failed
    s = cache.last.get(key)
    if s is None:
        return {"state": "unavailable" if failed else "missing"}
    if (not disk.generation or cache.current.get(key) != disk.generation or s.disk_id != key
            or _choice(s.interface, ("NVMe", "ATA")) is None):
        return {"state": "unavailable"}
    updated = None if s.source_changed else _count(s.updated, 1)
    received = _count(s.received, 1)
    age, receipt_age = _age(now, updated), _age(now, received)
    old = (stale or failed or key in cache.uncertain or s.source_changed
           or (age or 0) >= 3600 or (receipt_age or 0) >= 3600)
    state = "unavailable" if s.cache_empty else "stale" if old else (
        "unknown" if age is None or receipt_age is None else "valid")
    result = {
        "state": state, "interface": s.interface, "updated_unix_s": updated,
        "received_unix_s": received, "source_age_s": age, "receipt_age_s": receipt_age,
        "partial": _flag(s.partial), "truncated": _flag(s.truncated),
        "cache_empty": _flag(s.cache_empty), "source_changed": _flag(s.source_changed),
        "cache_stale": failed, "powered_seconds": _count(s.powered_seconds),
        "test_result": _choice(s.test_result, SmartData.TestResult.keys()),
        "test_remaining_pct": _count(s.test_remaining, 0, 100),
    }
    if s.interface == "ATA":
        result.update(
            supported=_flag(s.supported), enabled=_flag(s.enabled), failing=_flag(s.failing),
            bad_sectors=_count(s.bad_sectors), attributes_failing=_count(s.attributes_failing),
            attributes_failed_in_the_past=_count(s.attributes_failed_in_the_past),
            attributes_available=_flag(s.attributes_available),
            attributes=[_ata(a) for a in s.ata_attributes[:256]],
        )
    else:
        result.update(
            spare_pct=_count(s.avail_spare), spare_threshold_pct=_count(s.spare_thresh),
            used_pct=_count(s.percent_used), media_errors=_count(s.media_errors),
            unsafe_shutdowns=_count(s.unsafe_shutdowns), power_cycles=_count(s.power_cycles),
            controller_busy_minutes=_count(s.ctrl_busy_minutes),
            error_log_entries=_count(s.num_err_log_entries),
            host_read_bytes=_count(s.total_read_bytes), host_write_bytes=_count(s.total_written_bytes),
            composite_k=_count(s.composite_kelvin, 1),
            warning_threshold_k=_count(s.warn_composite_temp_thresh, 1),
            critical_threshold_k=_count(s.crit_composite_temp_thresh, 1),
            warning_minutes=_count(s.warn_composite_temp_time),
            critical_minutes=_count(s.crit_composite_temp_time),
            sensors_k=[_count(t, 1) for t in s.sensors[:8]], sensors_indexed=_flag(s.sensors_indexed),
            warnings=None if s.warnings is None else [
                _choice(code, _WARNINGS) or "unknown" for code in s.warnings[:32]],
        )
    return result


def _detector(disk, settings, overrides, stale):
    mode = _choice(settings.write_mode, ("off", "card", "alerts"))
    result = {"mode": mode, "sensitivity": _choice(settings.write_profile, PROFILES)}
    if mode in (None, "off"):
        return dict(result, state="disabled" if mode else "unavailable")
    stats = disk.statistics
    custom = overrides.get(stats.key, {}) if stats else {}
    limits = resolve_limits(settings.effective_limits(), custom)
    result.update(burst_min_mib_per_s=_number(limits.burst), burst_factor=_number(limits.burst_factor),
                  sustained_min_mib_per_s=_number(limits.sustained),
                  sustained_factor=_number(limits.sustained_factor))
    v = disk.writes
    if not v or not stats or stats.key != v.key or v.limits != limits:
        return dict(result, state="unavailable")
    reasons = []
    if v.burst:
        reasons.append("burst")
    if v.sustained:
        reasons.append("sustained")
    result.update(
        state="stale" if stale or stats.stale else "uncertain" if v.uncertain else "valid",
        baseline_mib_per_s=_number(v.baseline), learning=v.baseline is None,
        eligible_minutes=_count(v.learned), burst_covered_ns=_count(v.fast_ns),
        covered_minutes=_count(v.minutes), elevated_minutes=_count(v.elevated),
        burst_mib_per_s=_number(v.fast_rate), last_minute_mib_per_s=_number(v.minute_rate),
        burst_threshold_mib_per_s=_number(v.thresholds[0]),
        sustained_threshold_mib_per_s=_number(v.thresholds[1]),
        episode="recovering" if v.recovering else "active" if v.episode else "idle",
        reasons=reasons,
    )
    return result


def export_json(snapshot: SystemSnapshot | None, cache: SmartCache, settings: TempMonSettings,
                overrides: dict, *, offline: bool, now: float, monotonic: float,
                selected: DiskSnapshot | None = None) -> bytes:
    """Freeze the file before entering a nested Qt event loop. Selection uses identity."""
    disks = snapshot.disks if snapshot else []
    if selected is not None:
        if not any(d is selected for d in disks):
            raise ValueError("Selection expired")
        disks = [selected]
    age = _age(monotonic, snapshot.timestamp) if snapshot else None
    period = settings.update_interval_ms
    stale = offline or age is None or age * 1000 > 3 * period
    rows = []
    for i, disk in enumerate(disks, 1):
        old = stale or disk.io_stale
        model = disk.model
        if (type(model) is not str or not _MODEL.fullmatch(model) or model == disk.disk_id
                or (disk.serial_number and disk.serial_number.casefold() in model.casefold())):
            model = None
        rows.append({
            "id": f"disk_{i}", "model": model, "reported_kind": _choice(disk.kind, _KINDS),
            "smart_interface": _choice(disk.smart_interface, ("ATA", "NVMe")),
            "capacity_bytes": _count(disk.capacity_bytes, 1), "temperature_c": _number(disk.temp_c),
            "state": "stale" if old else "valid",
            "block_io": _statistics(disk.statistics, old),
            "smart": _smart(disk, cache, now, old),
            "write_detector": _detector(disk, settings, overrides, old),
        })
    document = {
        "schema_version": 1, "tempmon_version": __version__,
        "generated_utc": datetime.fromtimestamp(now, timezone.utc).isoformat().replace("+00:00", "Z"),
        "poll_interval_ms": _count(period), "telemetry_age_s": age,
        "state": "unavailable" if not snapshot else "stale" if stale else "valid",
        "disks": rows,
    }
    return (json.dumps(document, allow_nan=False, separators=(",", ":")) + "\n").encode("utf-8")
