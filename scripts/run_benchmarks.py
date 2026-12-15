#!/usr/bin/env python3
"""Comparative benchmark & reliability test suite: TempMon+Magpie vs Mission Center."""

from __future__ import annotations

import json
import multiprocessing
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

import psutil

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

from tempmon.collectors import CpuExtraCollector, DiskExtraCollector, GpuExtraCollector  # noqa: E402
from tempmon.magpie_client import MagpieClient  # noqa: E402

MC_MAGPIE_BIN = Path(
    "/var/lib/flatpak/app/io.missioncenter.MissionCenter/current/active/files/bin/missioncenter-magpie-glibc"
)
MC_HWDB = Path(
    "/var/lib/flatpak/app/io.missioncenter.MissionCenter/current/active/files/share/missioncenter/hw.db"
)
UV_BIN = Path.home() / ".local" / "bin" / "uv"


def _cpu_burn(stop_evt) -> None:
    x = 1.0001
    while not stop_evt.is_set():
        for _ in range(10000):
            x = (x * 1.000001) % 997.0 + 1.0


def _collect_tempmon_sample(
    client: MagpieClient,
    cpu_x: CpuExtraCollector,
    gpu_x: GpuExtraCollector,
    disk_x: DiskExtraCollector,
) -> dict:
    cpu = client.get_cpu()
    gpus = client.get_gpus()
    mem = client.get_memory()
    disks = client.get_disks()
    fans = client.get_fans()
    ce = cpu_x.collect(True)

    gpu_out = {}
    for gid, mg in gpus.items():
        ge = gpu_x.collect(gid, True, not mg.HasField("total_shared_memory"))
        fan_rpm = next((f.rpm for f in fans if f.hwmon_index == 3), ge.fan_rpm)
        gpu_out[gid] = {
            "name": mg.device_name if mg.HasField("device_name") else gid,
            "temp_c": mg.temperature_c if mg.HasField("temperature_c") else None,
            "vram_temp_c": ge.vram_temp_c,
            "mctrl_temp_c": ge.mctrl_temp_c,
            "pcie_temp_c": ge.pcie_temp_c,
            "vram_ch_max_c": ge.vram_ch_max_temp_c,
            "util_magpie_pct": mg.utilization_percent if mg.HasField("utilization_percent") else None,
            "util_effective_pct": mg.utilization_percent if mg.HasField("utilization_percent") else ge.utilization_pct,
            "render_pct": ge.render_pct,
            "compute_pct": ge.compute_pct,
            "video_pct": ge.video_pct,
            "copy_pct": ge.copy_pct,
            "vram_used_mib": round(mg.used_memory / 1048576, 1) if mg.HasField("used_memory") else None,
            "vram_total_mib": round(mg.total_memory / 1048576, 1) if mg.HasField("total_memory") else None,
            "gtt_used_mib": round(ge.gtt_used_bytes / 1048576, 1) if ge.gtt_used_bytes is not None else None,
            "gtt_total_mib": round(ge.gtt_total_bytes / 1048576, 1) if ge.gtt_total_bytes is not None else None,
            "power_card_w": round(mg.power_draw_watts, 2) if mg.HasField("power_draw_watts") else (round(ge.power_card_w, 2) if ge.power_card_w is not None else None),
            "power_chip_w": round(ge.power_chip_w, 2) if ge.power_chip_w is not None else None,
            "clock_gt0_mhz": mg.clock_speed_mhz if mg.HasField("clock_speed_mhz") else ge.gt0_clock_mhz,
            "clock_gt1_mhz": ge.gt1_clock_mhz,
            "fan_rpm": fan_rpm,
            "pcie_cur": f"Gen{mg.pcie_gen}x{mg.pcie_lanes}" if mg.HasField("pcie_gen") else None,
            "pcie_max": f"Gen{ge.max_pcie_gen}x{ge.max_pcie_lanes}" if ge.max_pcie_gen else None,
        }

    disk_out = {}
    for d in disks:
        de = disk_x.collect(d.id, not d.HasField("temperature_milli_k"))
        disk_out[d.id] = {
            "kind": d.kind,
            "temp_c": round((d.temperature_milli_k / 1000.0) - 273.15, 2) if d.HasField("temperature_milli_k") else de.fallback_temp_c,
            "busy_pct": round(d.busy_percent, 2),
            "rx_mb_s": round(d.rx_speed_bytes_ps / 1048576, 2),
            "tx_mb_s": round(d.tx_speed_bytes_ps / 1048576, 2),
            "resp_ms": round(d.response_time_ms, 2),
        }

    return {
        "cpu": {
            "usage_pct": round(cpu.total_usage_percent, 2),
            "freq_mhz": int(cpu.current_frequency_mhz),
            "temp_c": cpu.temperature_celsius if cpu.HasField("temperature_celsius") else None,
            "power_w": round(cpu.power_draw_w, 2) if cpu.HasField("power_draw_w") else None,
            "cores_temp_count": len(ce.core_temps_c),
        },
        "gpus": gpu_out,
        "memory": {
            "used_gib": round((mem.mem_total - mem.mem_available) / 1024**3, 3),
            "total_gib": round(mem.mem_total / 1024**3, 3),
            "zram_orig_mib": round(mem.zram_orig_size / 1048576, 1),
            "zram_compr_mib": round(mem.zram_compr_size / 1048576, 1),
        },
        "disks": disk_out,
    }


def _collect_mc_magpie_sample(mc_client: MagpieClient) -> dict:
    cpu = mc_client.get_cpu()
    gpus = mc_client.get_gpus()
    mem = mc_client.get_memory()
    disks = mc_client.get_disks()
    return {
        "cpu": {
            "usage_pct": round(cpu.total_usage_percent, 2),
            "freq_mhz": int(cpu.current_frequency_mhz),
            "temp_c": cpu.temperature_celsius if cpu.HasField("temperature_celsius") else None,
            "power_w": round(cpu.power_draw_w, 2) if cpu.HasField("power_draw_w") else None,
        },
        "gpus": {
            gid: {
                "name": mg.device_name if mg.HasField("device_name") else gid,
                "temp_c": mg.temperature_c if mg.HasField("temperature_c") else None,
                "util_pct": mg.utilization_percent if mg.HasField("utilization_percent") else None,
                "vram_used_mib": round(mg.used_memory / 1048576, 1) if mg.HasField("used_memory") else None,
                "power_w": round(mg.power_draw_watts, 2) if mg.HasField("power_draw_watts") else None,
                "clock_mhz": mg.clock_speed_mhz if mg.HasField("clock_speed_mhz") else None,
            }
            for gid, mg in gpus.items()
        },
        "memory": {
            "used_gib": round((mem.mem_total - mem.mem_available) / 1024**3, 3),
            "zram_compr_mib": round(mem.zram_compr_size / 1048576, 1),
        },
        "disks": {
            d.id: {
                "temp_c": round((d.temperature_milli_k / 1000.0) - 273.15, 2) if d.HasField("temperature_milli_k") else None,
                "busy_pct": round(d.busy_percent, 2),
                "rx_mb_s": round(d.rx_speed_bytes_ps / 1048576, 2),
                "tx_mb_s": round(d.tx_speed_bytes_ps / 1048576, 2),
            }
            for d in disks
        },
    }


def measure_proc_tree(pids: list[int], duration_s: float = 12.0) -> dict[int, dict]:
    procs = {}
    for pid in pids:
        try:
            p = psutil.Process(pid)
            p.cpu_percent(interval=None)
            procs[pid] = p
        except psutil.NoSuchProcess:
            pass

    samples: dict[int, list[tuple[float, float]]] = {pid: [] for pid in procs}
    end = time.monotonic() + duration_s
    while time.monotonic() < end:
        time.sleep(1.0)
        for pid, p in list(procs.items()):
            try:
                cpu = p.cpu_percent(interval=None)
                rss_mb = p.memory_info().rss / (1024 * 1024)
                samples[pid].append((rss_mb, cpu))
            except psutil.NoSuchProcess:
                pass

    out = {}
    for pid, pts in samples.items():
        if pts:
            out[pid] = {
                "name": procs[pid].name(),
                "rss_avg_mib": round(sum(x[0] for x in pts) / len(pts), 2),
                "rss_max_mib": round(max(x[0] for x in pts), 2),
                "cpu_avg_pct": round(sum(x[1] for x in pts) / len(pts), 2),
                "cpu_max_pct": round(max(x[1] for x in pts), 2),
            }
    return out


def run_scenarios(results: dict) -> None:
    os.environ.setdefault("MC_MAGPIE_HW_DB", str(ROOT_DIR / "share" / "hw.db"))
    tm_client = MagpieClient(minimal_warmup=True)
    mc_client = MagpieClient(magpie_bin=MC_MAGPIE_BIN, minimal_warmup=False)
    cpu_x = CpuExtraCollector()
    gpu_x = GpuExtraCollector()
    disk_x = DiskExtraCollector()

    tm_client.start(timeout_s=8.0)
    # Give MC magpie its own hwdb env via global env temporarily only in child? Already uses /usr/share/missioncenter/hw.db if host, or fallback
    mc_client.start(timeout_s=8.0)

    try:
        # Warm-up 4 ticks so nvtop process/utilization baseline initializes in both
        for _ in range(4):
            time.sleep(1.0)
            _collect_tempmon_sample(tm_client, cpu_x, gpu_x, disk_x)
            _collect_mc_magpie_sample(mc_client)

        sda_stat_before = Path("/sys/block/sda/stat").read_text().strip()

        # 1. IDLE
        print("[Scenario 1] Idle...")
        idle_tm, idle_mc = [], []
        for _ in range(3):
            time.sleep(1.0)
            idle_tm.append(_collect_tempmon_sample(tm_client, cpu_x, gpu_x, disk_x))
            idle_mc.append(_collect_mc_magpie_sample(mc_client))
        results["scenarios"]["idle"] = {"tempmon": idle_tm[-1], "mc_magpie": idle_mc[-1]}

        # 2. CPU LOAD
        print("[Scenario 2] CPU Load (12 worker processes, ~8s)...")
        stop_evt = multiprocessing.Event()
        workers = [multiprocessing.Process(target=_cpu_burn, args=(stop_evt,)) for _ in range(12)]
        for w in workers:
            w.start()
        try:
            cpu_samples_tm, cpu_samples_mc = [], []
            for _ in range(7):
                time.sleep(1.0)
                cpu_samples_tm.append(_collect_tempmon_sample(tm_client, cpu_x, gpu_x, disk_x))
                cpu_samples_mc.append(_collect_mc_magpie_sample(mc_client))
            results["scenarios"]["cpu_load"] = {
                "tempmon_peak": max(cpu_samples_tm, key=lambda s: s["cpu"]["usage_pct"]),
                "mc_magpie_peak": max(cpu_samples_mc, key=lambda s: s["cpu"]["usage_pct"]),
            }
        finally:
            stop_evt.set()
            for w in workers:
                w.join(timeout=2.0)
                if w.is_alive():
                    w.kill()
        time.sleep(1.5)

        # 3. GPU GRAPHICS LOAD (vkcube)
        print("[Scenario 3] GPU Graphics Load (vkcube, ~8s)...")
        vk_proc = subprocess.Popen(
            ["vkcube"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        try:
            gpu_tm, gpu_mc = [], []
            for _ in range(7):
                time.sleep(1.0)
                gpu_tm.append(_collect_tempmon_sample(tm_client, cpu_x, gpu_x, disk_x))
                gpu_mc.append(_collect_mc_magpie_sample(mc_client))
            results["scenarios"]["gpu_graphics"] = {
                "tempmon_peak": max(
                    gpu_tm,
                    key=lambda s: next(iter(s["gpus"].values()))["render_pct"] or 0.0,
                ),
                "mc_magpie_last": gpu_mc[-1],
            }
        finally:
            vk_proc.terminate()
            try:
                vk_proc.wait(timeout=3.0)
            except subprocess.TimeoutExpired:
                vk_proc.kill()
        time.sleep(1.5)

        # 4. OPENVINO INFERENCE ON INTEL ARC B580
        print("[Scenario 4] OpenVINO GPU inference on Arc B580...")
        ov_script = """
import time, numpy as np, openvino as ov
from openvino import opset13 as opset
core = ov.Core()
print("OV_DEVICES:", core.available_devices, flush=True)
if "GPU" not in core.available_devices:
    raise RuntimeError(f"GPU not in available_devices: {core.available_devices}")
a = opset.parameter([1, 2048, 2048], np.float16, name="A")
b = opset.parameter([1, 2048, 2048], np.float16, name="B")
mm = opset.matmul(a, b, False, False)
res = opset.result(mm, name="Y")
model = ov.Model([res], [a, b], "gemm_bench")
compiled = core.compile_model(model, "GPU")
req = compiled.create_infer_request()
x = np.ones((1, 2048, 2048), dtype=np.float16)
req.set_input_tensor(0, ov.Tensor(x))
req.set_input_tensor(1, ov.Tensor(x))
print("OV_COMPILED_OK", flush=True)
t0 = time.monotonic()
iters = 0
while time.monotonic() - t0 < 10.0:
    req.infer()
    iters += 1
print(f"OV_DONE iters={iters}", flush=True)
"""
        ov_proc = subprocess.Popen(
            [str(UV_BIN), "run", "--python", "3.12", "--no-project", "--with", "openvino", "--with", "numpy", "python3", "-c", ov_script],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        ov_tm, ov_mc = [], []
        try:
            deadline = time.monotonic() + 90.0
            compiled_seen = False
            while time.monotonic() < deadline and ov_proc.poll() is None:
                if ov_proc.stdout:
                    line = ov_proc.stdout.readline()
                    if line:
                        print("  [OV]", line.strip())
                        if "OV_COMPILED_OK" in line:
                            compiled_seen = True
                            break
                else:
                    time.sleep(0.2)
            if compiled_seen:
                for _ in range(8):
                    time.sleep(1.0)
                    ov_tm.append(_collect_tempmon_sample(tm_client, cpu_x, gpu_x, disk_x))
                    ov_mc.append(_collect_mc_magpie_sample(mc_client))
            out_rest, _ = ov_proc.communicate(timeout=30)
            results["scenarios"]["openvino_gpu"] = {
                "status": "ok" if compiled_seen and ov_tm else f"rc={ov_proc.returncode}",
                "log_tail": (out_rest or "")[-500:],
                "tempmon_peak": max(
                    ov_tm,
                    key=lambda s: next(iter(s["gpus"].values()))["compute_pct"] or 0.0,
                )
                if ov_tm
                else None,
                "mc_magpie_peak": max(
                    ov_mc,
                    key=lambda s: next(iter(s["gpus"].values()))["power_w"] or 0.0,
                )
                if ov_mc
                else None,
            }
        except Exception as exc:
            ov_proc.kill()
            results["scenarios"]["openvino_gpu"] = {"status": f"error: {exc}"}
        time.sleep(1.5)

        # 5. ACTIVE NVME DISK I/O
        print("[Scenario 5] Active NVMe Disk I/O...")
        bench_file = ROOT_DIR.parent / ".bench_disk_io.tmp"
        disk_tm, disk_mc = [], []
        try:
            chunk = os.urandom(1024 * 1024)
            # Write ~350 MiB with fsync
            with open(bench_file, "wb", buffering=0) as f:
                for i in range(350):
                    f.write(chunk)
                    if i % 100 == 99:
                        os.fsync(f.fileno())
                        disk_tm.append(_collect_tempmon_sample(tm_client, cpu_x, gpu_x, disk_x))
                        disk_mc.append(_collect_mc_magpie_sample(mc_client))
                os.fsync(f.fileno())
            time.sleep(0.5)
            # Read back via posix_fadvise DONTNEED to force real NVMe read
            fd = os.open(bench_file, os.O_RDONLY)
            try:
                os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_DONTNEED)
                read_bytes = 0
                while True:
                    b = os.read(fd, 4 * 1024 * 1024)
                    if not b:
                        break
                    read_bytes += len(b)
                    if read_bytes % (128 * 1024 * 1024) == 0:
                        disk_tm.append(_collect_tempmon_sample(tm_client, cpu_x, gpu_x, disk_x))
                        disk_mc.append(_collect_mc_magpie_sample(mc_client))
            finally:
                os.close(fd)
            time.sleep(1.0)
            disk_tm.append(_collect_tempmon_sample(tm_client, cpu_x, gpu_x, disk_x))
            disk_mc.append(_collect_mc_magpie_sample(mc_client))
            results["scenarios"]["disk_io"] = {
                "tempmon_peak_nvme": max(disk_tm, key=lambda s: s["disks"].get("nvme0n1", {}).get("busy_pct", 0.0))["disks"].get("nvme0n1"),
                "mc_magpie_peak_nvme": max(disk_mc, key=lambda s: s["disks"].get("nvme0n1", {}).get("busy_pct", 0.0))["disks"].get("nvme0n1"),
            }
        finally:
            bench_file.unlink(missing_ok=True)

        sda_stat_after = Path("/sys/block/sda/stat").read_text().strip()
        results["hdd_sda_stat_unchanged"] = (sda_stat_before == sda_stat_after)
        results["hdd_sda_stat_before"] = sda_stat_before
        results["hdd_sda_stat_after"] = sda_stat_after

    finally:
        tm_client.stop()
        mc_client.stop()


def run_resource_and_lifecycle_tests(results: dict) -> None:
    print("[Resources 1/3] Measuring TempMon (open window) + Magpie...")
    tm_open = subprocess.Popen(["/usr/bin/python3", str(ROOT_DIR / "tempmon_linux.py")])
    try:
        time.sleep(4.0)
        children = psutil.Process(tm_open.pid).children(recursive=True)
        pids = [tm_open.pid] + [c.pid for c in children]
        res_open = measure_proc_tree(pids, duration_s=12.0)
        results["resources"]["tempmon_open"] = res_open

        # Crash recovery test while GUI is running
        magpie_child = next((c for c in children if "tempmon-magpie" in c.name()), None)
        if magpie_child:
            old_pid = magpie_child.pid
            os.kill(old_pid, signal.SIGKILL)
            time.sleep(2.5)
            new_children = psutil.Process(tm_open.pid).children(recursive=True)
            new_magpie = next((c for c in new_children if "tempmon-magpie" in c.name()), None)
            results["lifecycle"]["gui_crash_recovery"] = {
                "old_pid": old_pid,
                "recovered": new_magpie is not None and new_magpie.pid != old_pid,
                "new_pid": new_magpie.pid if new_magpie else None,
            }
    finally:
        tm_open.terminate()
        tm_open.wait(timeout=5.0)
    time.sleep(1.0)
    leftover_open = [p.pid for p in psutil.process_iter(["name"]) if p.info["name"] == "tempmon-magpie"]
    results["lifecycle"]["clean_exit_after_open"] = (len(leftover_open) == 0)

    print("[Resources 2/3] Measuring TempMon (minimized to tray) + Magpie...")
    tm_tray = subprocess.Popen(["/usr/bin/python3", str(ROOT_DIR / "tempmon_linux.py"), "--minimized"])
    try:
        time.sleep(4.0)
        children = psutil.Process(tm_tray.pid).children(recursive=True)
        pids = [tm_tray.pid] + [c.pid for c in children]
        results["resources"]["tempmon_tray"] = measure_proc_tree(pids, duration_s=12.0)
    finally:
        tm_tray.terminate()
        tm_tray.wait(timeout=5.0)
    time.sleep(1.0)
    leftover_tray = [p.pid for p in psutil.process_iter(["name"]) if p.info["name"] == "tempmon-magpie"]
    results["lifecycle"]["clean_exit_after_tray"] = (len(leftover_tray) == 0)

    print("[Resources 3/3] Measuring Mission Center (Flatpak) + Simultaneous TempMon...")
    mc_gui = subprocess.Popen(["flatpak", "run", "io.missioncenter.MissionCenter"])
    tm_sim = subprocess.Popen(["/usr/bin/python3", str(ROOT_DIR / "tempmon_linux.py")])
    try:
        time.sleep(5.0)
        mc_pids = []
        tm_pids = [tm_sim.pid] + [c.pid for c in psutil.Process(tm_sim.pid).children(recursive=True)]
        for p in psutil.process_iter(["pid", "name"]):
            if p.info["name"] in ("missioncenter", "missioncenter-magpie-glibc", "missioncenter-magpie-musl"):
                mc_pids.append(p.info["pid"])
        results["lifecycle"]["simultaneous_run"] = {
            "tempmon_pids": tm_pids,
            "missioncenter_pids": mc_pids,
            "both_alive": (len(tm_pids) >= 2 and len(mc_pids) >= 2),
        }
        results["resources"]["mission_center"] = measure_proc_tree(mc_pids, duration_s=12.0)
    finally:
        tm_sim.terminate()
        tm_sim.wait(timeout=5.0)
        subprocess.run(["flatpak", "kill", "io.missioncenter.MissionCenter"], capture_output=True)
        try:
            mc_gui.wait(timeout=5.0)
        except subprocess.TimeoutExpired:
            mc_gui.kill()


def main() -> int:
    results = {"scenarios": {}, "resources": {}, "lifecycle": {}}
    run_scenarios(results)
    run_resource_and_lifecycle_tests(results)

    out_path = ROOT_DIR / "scripts" / "benchmark_results.json"
    out_path.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nSaved full benchmark results to {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
