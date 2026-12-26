"""Supplemental Intel Xe GPU telemetry absent from Magpie.

Only reads fields that Magpie does not already expose (or clears), preserving
full multi-GPU and multi-vendor support.
"""

from __future__ import annotations

import ctypes
import fcntl
import math
import os
import struct
import time
from collections.abc import Collection
from dataclasses import dataclass, field
from pathlib import Path

# DRM_IOCTL_XE_DEVICE_QUERY from <drm/xe_drm.h>
_DRM_IOCTL_XE_DEVICE_QUERY = (3 << 30) | (40 << 16) | (ord("d") << 8) | 0x40
_DRM_XE_DEVICE_QUERY_MEM_REGIONS = 1
_MEM_CLASS_SYSMEM = 0  # DRM_XE_MEM_REGION_CLASS_SYSMEM
_MEM_CLASS_VRAM = 1    # DRM_XE_MEM_REGION_CLASS_VRAM


class _XeDeviceQuery(ctypes.Structure):
    _fields_ = [
        ("extensions", ctypes.c_uint64),
        ("query", ctypes.c_uint32),
        ("size", ctypes.c_uint32),
        ("data", ctypes.c_uint64),
        ("reserved", ctypes.c_uint64 * 2),
    ]


class _XeMemRegion(ctypes.Structure):
    _fields_ = [
        ("mem_class", ctypes.c_uint16),
        ("instance", ctypes.c_uint16),
        ("min_page_size", ctypes.c_uint32),
        ("total_size", ctypes.c_uint64),
        ("used", ctypes.c_uint64),
        ("cpu_visible_size", ctypes.c_uint64),
        ("cpu_visible_used", ctypes.c_uint64),
        ("reserved", ctypes.c_uint64 * 6),
    ]


def _read_text(path: Path | str) -> str | None:
    try:
        # A temporarily unavailable sysfs attribute can return EAGAIN.
        # Python 3.13's text decoder cannot handle the resulting None.
        data = Path(path).read_bytes()
        return data.decode("utf-8").strip() if data is not None else None
    except (OSError, UnicodeDecodeError):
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


def _pcie_speed_to_gen(speed_str: str | None) -> int | None:
    if not speed_str:
        return None
    try:
        gts = float(speed_str.split()[0])
    except (ValueError, IndexError):
        return None
    if gts >= 63.0:
        return 6
    if gts >= 31.0:
        return 5
    if gts >= 15.0:
        return 4
    if gts >= 7.5:
        return 3
    if gts >= 4.5:
        return 2
    if gts >= 2.0:
        return 1
    return None


@dataclass
class GpuExtraData:
    driver: str | None = None
    utilization_pct: float | None = None
    render_pct: float | None = None
    compute_pct: float | None = None
    video_pct: float | None = None
    copy_pct: float | None = None

    gtt_total_bytes: int | None = None
    gtt_used_bytes: int | None = None

    vram_temp_c: float | None = None
    mctrl_temp_c: float | None = None
    pcie_temp_c: float | None = None
    vram_ch_max_temp_c: float | None = None

    power_card_w: float | None = None
    power_chip_w: float | None = None
    voltage_v: float | None = None

    gt0_clock_mhz: float | None = None
    gt0_max_mhz: float | None = None
    gt0_idle_state: str | None = None
    gt1_clock_mhz: float | None = None
    gt1_max_mhz: float | None = None
    gt1_idle_state: str | None = None

    fan_rpm: float | None = None
    fan_pwm_pct: float | None = None

    max_pcie_gen: int | None = None
    max_pcie_lanes: int | None = None

    throttling_active: bool | None = None
    throttle_reasons: str | None = None

    proc_engines: dict[int, dict[str, float]] = field(default_factory=dict)


class _XeDeviceTracker:
    """Per-GPU supplemental collector for Intel `xe` devices."""

    def __init__(self, gpu_id: str, pci_dir: Path) -> None:
        self.gpu_id = gpu_id
        self.pci_dir = pci_dir
        self.driver = self._resolve_driver(pci_dir)
        self.hwmon_dir = self._find_hwmon(pci_dir)
        self.drm_dev_dir = self._find_drm_device_dir(pci_dir)
        self.render_node = self._find_render_node(pci_dir)
        self.upstream_pci_dir = self._find_upstream_bridge(pci_dir)

        self._prev_ts: float | None = None
        self._prev_energy_card_uj: float | None = None
        self._prev_energy_pkg_uj: float | None = None
        self._prev_gt0_idle_ms: float | None = None

        self._fdinfo_paths: list[tuple[int, str]] = []
        self._last_fd_scan: float | None = None
        self._last_hwmon_search = time.monotonic()
        self._prev_fd_clients: dict[str, dict[str, int]] = {}
        self._prev_fd_totals: dict[str, int] = {}
        self._prev_pid_clients: dict[tuple[int, str], dict[str, int]] = {}

    @staticmethod
    def _resolve_driver(pci_dir: Path) -> str | None:
        drv = pci_dir / "driver"
        if drv.is_symlink():
            return drv.resolve().name
        return None

    @staticmethod
    def _find_hwmon(pci_dir: Path) -> Path | None:
        hw_root = pci_dir / "hwmon"
        if not hw_root.is_dir():
            return None
        for p in sorted(hw_root.glob("hwmon*")):
            if p.is_dir():
                return p
        return None

    @staticmethod
    def _find_drm_device_dir(pci_dir: Path) -> Path | None:
        drm_root = pci_dir / "drm"
        if not drm_root.is_dir():
            return None
        for card in sorted(drm_root.glob("card[0-9]*")):
            if (card / "device").exists():
                return card / "device"
        return pci_dir

    @staticmethod
    def _find_render_node(pci_dir: Path) -> Path | None:
        drm_root = pci_dir / "drm"
        if not drm_root.is_dir():
            return None
        for rnode in sorted(drm_root.glob("renderD[0-9]*")):
            dev_path = Path("/dev/dri") / rnode.name
            if dev_path.exists():
                return dev_path
        return None

    @staticmethod
    def _find_upstream_bridge(pci_dir: Path) -> Path | None:
        """Walk parent PCIe bridges when endpoint shows internal switch Gen1 x1."""
        try:
            cur = pci_dir.resolve()
        except OSError:
            return None

        ep_gen = _pcie_speed_to_gen(_read_text(cur / "max_link_speed")) or 0
        ep_width = _read_int(cur / "max_link_width") or 0

        best = cur
        parent = cur.parent
        # Stop at pci0000:00 root bus
        while parent != parent.parent and (parent / "vendor").exists():
            p_gen = _pcie_speed_to_gen(_read_text(parent / "max_link_speed")) or 0
            p_width = _read_int(parent / "max_link_width") or 0
            # Internal Intel Battlemage upstream switch port (8086) carries real link speed/width
            if p_gen > ep_gen or p_width > ep_width:
                best = parent
                break
            parent = parent.parent
        return best

    def _query_gtt_memory(self) -> tuple[int | None, int | None]:
        if self.driver != "xe" or not self.render_node:
            return None, None
        try:
            fd = os.open(self.render_node, os.O_RDWR)
        except OSError:
            return None, None
        try:
            q = _XeDeviceQuery(query=_DRM_XE_DEVICE_QUERY_MEM_REGIONS)
            fcntl.ioctl(fd, _DRM_IOCTL_XE_DEVICE_QUERY, q)
            if q.size < 8:
                return None, None
            buf = (ctypes.c_ubyte * q.size)()
            q.data = ctypes.addressof(buf)
            fcntl.ioctl(fd, _DRM_IOCTL_XE_DEVICE_QUERY, q)
            num_regions = struct.unpack_from("<I", buf, 0)[0]
            offset = 8
            reg_size = ctypes.sizeof(_XeMemRegion)
            gtt_total = 0
            gtt_used = 0
            found_gtt = False
            for i in range(num_regions):
                if offset + (i + 1) * reg_size > q.size:
                    break
                r = _XeMemRegion.from_buffer(buf, offset + i * reg_size)
                if r.mem_class == _MEM_CLASS_SYSMEM:
                    found_gtt = True
                    gtt_total += r.total_size
                    gtt_used += r.used
            if found_gtt:
                return gtt_total, gtt_used
        except OSError:
            return None, None
        finally:
            os.close(fd)
        return None, None

    def _scan_fdinfo_paths(self) -> list[tuple[int, str]] | None:
        uid = os.getuid()
        found: list[tuple[int, str]] = []
        try:
            for entry in os.scandir("/proc"):
                if not entry.name.isdigit():
                    continue
                pid = int(entry.name)
                try:
                    if entry.stat().st_uid != uid:
                        continue
                    fd_dir = f"/proc/{pid}/fd"
                    for fd_ent in os.scandir(fd_dir):
                        try:
                            target = os.readlink(fd_ent.path)
                            if "/dev/dri/" in target:
                                found.append((pid, f"/proc/{pid}/fdinfo/{fd_ent.name}"))
                        except OSError:
                            pass
                except OSError:
                    pass
        except OSError:
            return None
        return found

    def _sample_fdinfo_engines(self) -> tuple[dict[str, float], dict[int, dict[str, float]]]:
        now = time.monotonic()
        if self._last_fd_scan is None or now - self._last_fd_scan >= 5.0:
            paths = self._scan_fdinfo_paths()
            if paths is not None:
                self._fdinfo_paths = paths
            self._last_fd_scan = now

        clients: dict[str, dict[str, int]] = {}
        pid_clients: dict[tuple[int, str], dict[str, int]] = {}
        totals: dict[str, int] = {}

        for pid, fpath in self._fdinfo_paths:
            try:
                txt = Path(fpath).read_text(encoding="utf-8")
            except OSError:
                continue
            if "drm-driver:\txe" not in txt and "drm-driver: xe" not in txt:
                continue

            cid = None
            pdev = None
            eng: dict[str, int] = {}
            tot: dict[str, int] = {}
            for line in txt.splitlines():
                if line.startswith("drm-client-id:"):
                    cid = line.split(":", 1)[1].strip()
                elif line.startswith("drm-pdev:"):
                    pdev = line.split(":", 1)[1].strip().lower()
                elif line.startswith("drm-cycles-"):
                    k, v = line.split(":", 1)
                    try:
                        eng[k[11:]] = int(v.strip())
                    except ValueError:
                        pass
                elif line.startswith("drm-total-cycles-"):
                    k, v = line.split(":", 1)
                    try:
                        tot[k[17:]] = int(v.strip())
                    except ValueError:
                        pass

            if pdev and pdev != self.gpu_id.lower():
                continue
            if not cid:
                continue

            c_dict = clients.setdefault(cid, {})
            pc_dict = pid_clients.setdefault((pid, cid), {})
            for k, v in eng.items():
                if v > c_dict.get(k, 0):
                    c_dict[k] = v
                if v > pc_dict.get(k, 0):
                    pc_dict[k] = v
            for k, v in tot.items():
                if v > totals.get(k, 0):
                    totals[k] = v

        eng_pct: dict[str, float] = {}
        dt_map: dict[str, int] = {}
        if self._prev_fd_clients and self._prev_fd_totals:
            for eng_name in ("rcs", "ccs", "vcs", "vecs", "bcs"):
                dt_cyc = totals.get(eng_name, 0) - self._prev_fd_totals.get(eng_name, 0)
                if dt_cyc <= 0:
                    continue
                dt_map[eng_name] = dt_cyc
                dc = sum(
                    max(0, c_vals.get(eng_name, 0) - self._prev_fd_clients[cid].get(eng_name, 0))
                    for cid, c_vals in clients.items()
                    if cid in self._prev_fd_clients
                )
                eng_pct[eng_name] = max(0.0, min(100.0, 100.0 * dc / dt_cyc))

        proc_eng: dict[int, dict[str, float]] = {}
        if dt_map and self._prev_pid_clients:
            for (pid, cid), c_vals in pid_clients.items():
                prev = self._prev_pid_clients.get((pid, cid))
                if not prev:
                    continue
                p_stats = proc_eng.setdefault(pid, {"gpu": 0.0, "enc": 0.0, "dec": 0.0})
                for eng_name, dt_cyc in dt_map.items():
                    dc = max(0, c_vals.get(eng_name, 0) - prev.get(eng_name, 0))
                    pct = max(0.0, min(100.0, 100.0 * dc / dt_cyc))
                    if eng_name in ("rcs", "ccs", "bcs"):
                        p_stats["gpu"] = max(p_stats["gpu"], pct)
                    elif eng_name in ("vcs", "vecs"):
                        p_stats["enc"] = max(p_stats["enc"], pct)
                        p_stats["dec"] = max(p_stats["dec"], pct)

        self._prev_fd_clients = clients
        self._prev_fd_totals = totals
        self._prev_pid_clients = pid_clients
        return eng_pct, proc_eng

    def _read_throttle_reasons(self, gt_dir: Path) -> tuple[bool, list[str]]:
        tdir = gt_dir / "freq0" / "throttle"
        if not tdir.is_dir():
            return False, []
        status = _read_int(tdir / "status") or 0
        if status == 0:
            return False, []
        reasons_txt = _read_text(tdir / "reasons")
        if reasons_txt and reasons_txt != "none":
            return True, [reasons_txt]
        active: list[str] = []
        for f in sorted(tdir.glob("reason_*")):
            if (_read_int(f) or 0) > 0:
                active.append(f.name.removeprefix("reason_"))
        return True, active

    def reset_fdinfo_baseline(self) -> None:
        self._prev_fd_clients.clear()
        self._prev_fd_totals.clear()
        self._prev_pid_clients.clear()

    def collect(
        self, include_details: bool = True, need_gtt: bool | None = None, *,
        need_clock: bool = False, need_load: bool = False,
        need_rpm: bool = True, need_pwm: bool = True,
    ) -> GpuExtraData:
        data = GpuExtraData(driver=self.driver)
        now = time.monotonic()
        raw_dt = now - (self._prev_ts or now)
        valid_dt = raw_dt >= 0.2
        dt = max(0.1, raw_dt)
        self._prev_ts = now

        if self.driver != "xe":
            # Non-Xe GPUs rely directly on Magpie; only check PCIe max if useful.
            if include_details and self.upstream_pci_dir:
                data.max_pcie_gen = _pcie_speed_to_gen(_read_text(self.upstream_pci_dir / "max_link_speed"))
                data.max_pcie_lanes = _read_int(self.upstream_pci_dir / "max_link_width")
            return data

        # A driver can publish hwmon after the PCI device first appears.
        if self.hwmon_dir is None and now - self._last_hwmon_search >= 5.0:
            self.hwmon_dir = self._find_hwmon(self.pci_dir)
            self._last_hwmon_search = now

        # Hardware monitor sensors (xe hwmon)
        if self.hwmon_dir:
            e_card = _read_float(self.hwmon_dir / "energy1_input")
            e_pkg = _read_float(self.hwmon_dir / "energy2_input")
            if valid_dt:
                if e_card is not None and self._prev_energy_card_uj is not None and e_card >= self._prev_energy_card_uj:
                    data.power_card_w = ((e_card - self._prev_energy_card_uj) / 1e6) / dt
                if e_pkg is not None and self._prev_energy_pkg_uj is not None and e_pkg >= self._prev_energy_pkg_uj:
                    data.power_chip_w = ((e_pkg - self._prev_energy_pkg_uj) / 1e6) / dt
            self._prev_energy_card_uj = e_card
            self._prev_energy_pkg_uj = e_pkg

            if include_details:
                ch_temps: list[float] = []
                for lbl_path in sorted(self.hwmon_dir.glob("temp*_label")):
                    lbl = _read_text(lbl_path)
                    if not lbl:
                        continue
                    inp = lbl_path.with_name(lbl_path.name.replace("_label", "_input"))
                    val = _read_float(inp, scale=0.001)
                    if val is None:
                        continue
                    if lbl == "vram":
                        data.vram_temp_c = val
                    elif lbl == "mctrl":
                        data.mctrl_temp_c = val
                    elif lbl == "pcie":
                        data.pcie_temp_c = val
                    elif lbl.startswith("vram_ch_"):
                        ch_temps.append(val)
                if ch_temps:
                    data.vram_ch_max_temp_c = max(ch_temps)

                # Voltage (if exposed by driver)
                for in_path in sorted(self.hwmon_dir.glob("in*_input")):
                    val = _read_float(in_path, scale=0.001)
                    if val is not None:
                        data.voltage_v = val
                        break

                if need_rpm:
                    data.fan_rpm = _read_float(self.hwmon_dir / "fan1_input")
                pwm_raw = _read_float(self.hwmon_dir / "pwm1") if need_pwm else None
                if pwm_raw is not None:
                    data.fan_pwm_pct = max(0.0, min(100.0, pwm_raw * 100.0 / 255.0))

        # GT0 / GT1 frequencies & GT0 idle residency (works even when fdinfo is skipped in tray)
        gt0_active: float | None = None
        if self.drm_dev_dir:
            gt0 = self.drm_dev_dir / "tile0" / "gt0"
            gt1 = self.drm_dev_dir / "tile0" / "gt1"

            if gt0.is_dir():
                gt_idle = _read_float(gt0 / "gtidle" / "idle_residency_ms")
                if valid_dt and gt_idle is not None and self._prev_gt0_idle_ms is not None and gt_idle >= self._prev_gt0_idle_ms:
                    d_idle_s = (gt_idle - self._prev_gt0_idle_ms) / 1000.0
                    gt0_active = max(0.0, min(100.0, 100.0 * (1.0 - d_idle_s / dt)))
                self._prev_gt0_idle_ms = gt_idle

                if include_details or need_clock:
                    act0 = _read_float(gt0 / "freq0" / "act_freq")
                    cur0 = _read_float(gt0 / "freq0" / "cur_freq")
                    data.gt0_clock_mhz = act0 if (act0 is not None and act0 > 0) else cur0
                if include_details:
                    data.gt0_max_mhz = _read_float(gt0 / "freq0" / "rp0_freq") or _read_float(gt0 / "freq0" / "max_freq")
                    data.gt0_idle_state = _read_text(gt0 / "gtidle" / "idle_status")

            if include_details and gt1.is_dir():
                act1 = _read_float(gt1 / "freq0" / "act_freq")
                cur1 = _read_float(gt1 / "freq0" / "cur_freq")
                data.gt1_clock_mhz = act1 if (act1 is not None and act1 > 0) else cur1
                data.gt1_max_mhz = _read_float(gt1 / "freq0" / "rp0_freq") or _read_float(gt1 / "freq0" / "max_freq")
                data.gt1_idle_state = _read_text(gt1 / "gtidle" / "idle_status")

            if include_details:
                t0, r0 = self._read_throttle_reasons(gt0)
                t1, r1 = self._read_throttle_reasons(gt1)
                data.throttling_active = t0 or t1
                reasons = [*(f"GT0:{x}" for x in r0), *(f"GT1:{x}" for x in r1)]
                data.throttle_reasons = ", ".join(reasons) if reasons else "None"

        if need_gtt is None:
            need_gtt = include_details
        if need_gtt:
            data.gtt_total_bytes, data.gtt_used_bytes = self._query_gtt_memory()

        if include_details and self.upstream_pci_dir:
            data.max_pcie_gen = _pcie_speed_to_gen(_read_text(self.upstream_pci_dir / "max_link_speed"))
            data.max_pcie_lanes = _read_int(self.upstream_pci_dir / "max_link_width")

        if include_details or need_load:
            eng_pct, proc_eng = self._sample_fdinfo_engines()
            if eng_pct:
                data.render_pct = eng_pct.get("rcs")
                data.compute_pct = eng_pct.get("ccs")
                vcs = eng_pct.get("vcs")
                vecs = eng_pct.get("vecs")
                if vcs is not None or vecs is not None:
                    data.video_pct = max(v for v in (vcs, vecs) if v is not None)
                data.copy_pct = eng_pct.get("bcs")
                data.utilization_pct = max(eng_pct.values())
            elif gt0_active is not None:
                data.utilization_pct = gt0_active
            data.proc_engines = proc_eng
        else:
            # Never compute a delta across a pause. GT0 covers the first sample.
            self.reset_fdinfo_baseline()
            data.utilization_pct = gt0_active

        return data


class GpuExtraCollector:
    """Manages per-GPU supplemental trackers keyed by GPU ID."""

    def __init__(self) -> None:
        self._trackers: dict[str, _XeDeviceTracker] = {}

    def reset_missing_baselines(self, gpu_ids: Collection[str]) -> None:
        for gid, tracker in self._trackers.items():
            if gid not in gpu_ids:
                tracker.reset_fdinfo_baseline()

    def collect(
        self,
        gpu_id: str,
        include_details: bool = True,
        need_gtt: bool | None = None,
        *,
        need_clock: bool = False,
        need_load: bool = False,
        need_rpm: bool = True,
        need_pwm: bool = True,
    ) -> GpuExtraData:
        tracker = self._trackers.get(gpu_id)
        if tracker is None:
            pci_dir = Path("/sys/bus/pci/devices") / gpu_id
            if not pci_dir.exists():
                return GpuExtraData()
            tracker = _XeDeviceTracker(gpu_id, pci_dir)
            self._trackers[gpu_id] = tracker
        return tracker.collect(
            include_details=include_details, need_gtt=need_gtt,
            need_clock=need_clock, need_load=need_load, need_rpm=need_rpm, need_pwm=need_pwm,
        )
