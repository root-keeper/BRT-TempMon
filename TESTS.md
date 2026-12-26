# Benchmark and Reliability Test Results

The results below were recorded during the 2.0.0 test run on physical hardware.
The public rebranding/reissue pass did not repeat the full hardware benchmark:

- **OS:** Debian GNU/Linux 14 (`forky/sid`), kernel `7.3.5+deb14-amd64`, KDE Plasma Wayland (`wayland-0`)
- **CPU:** Intel Core i5-10400F (6C / 12T)
- **GPU:** Intel Arc B580 12 GB (Battlemage G21, `xe` driver)
- **RAM:** 16 GB DDR4 (`15.44 GiB` available to the OS) + `zram0`
- **Storage:** `nvme0n1` (Samsung 970 EVO Plus 500GB), `sdb` (Kingston SSD 120GB), `sda` (WD HDD 1TB), `sdc` (USB)
- **Reference:** Mission Center v1.2.0 (`io.missioncenter.MissionCenter`, Flatpak) and its `missioncenter-magpie-glibc` backend
- **Raw results:** [scripts/benchmark_results.json](scripts/benchmark_results.json) (collected with [scripts/run_benchmarks.py](scripts/run_benchmarks.py))

---

## 1. Comparative load scenarios (BRT™ TempMon + Magpie vs Mission Center Magpie)

### Scenario 1: Idle
| Metric | BRT™ TempMon (Magpie + extra) | Mission Center Magpie | Comment |
| :--- | :--- | :--- | :--- |
| CPU load / frequency | `18.78%` / `4000 MHz` | `18.40%` / `4002 MHz` | Within polling asynchrony |
| CPU temperature / power | `48.0°C` / `20.09 W` | `48.0°C` / `19.89 W` | Matches |
| CPU per-core temperature | `6 cores` (`Core 0..5`) | Not provided | Collected by `CpuExtraCollector` |
| GPU temperature (pkg) / extra sensors | `57.0°C` / VRAM `60°C`, MCtrl `58°C`, PCIe `60°C`, ch max `60°C` | `57.0°C` / none | Extra sensors via `xe` `hwmon` |
| GPU load (Magpie / Render) | `4.0%` / Render `9.09%` | `4.0%` | — |
| GPU VRAM / GTT | `3054.0 / 12216.0 MiB` / GTT `91.7 / 15810.9 MiB` | `3054.0 MiB` / GTT not reported | GTT via `DRM_IOCTL_XE_DEVICE_QUERY` |
| GPU power (Card / Chip) | `43.48 W` / `27.12 W` | `43.43 W` / none | `energy1_input` vs `energy2_input` |
| GPU frequency (GT0 / GT1) | `1200 MHz` / `1200 MHz` | `1200 MHz` / none | GT1 (Media GT) from sysfs |
| GPU PCIe (current / max) | `Gen3x8` / `Gen4x8` | `Gen3x8` / `None` | Max PCIe from upstream bridge `01:00.0` |
| RAM / ZRAM compressed | `5.855 GiB` / `317.7 MiB` | `5.855 GiB` / `317.7 MiB` | Identical to the thousandth |
| Disk temperature (`nvme0n1` / `sda` / `sdb` / `sdc`) | `42.85°C` / `32.85°C` / `32.85°C` / `N/A` | `42.85°C` / `32.85°C` / `32.85°C` / `N/A` | Identical |

### Scenario 2: CPU load (12 worker processes)
| Metric | BRT™ TempMon (peak) | Mission Center Magpie (peak) |
| :--- | :--- | :--- |
| CPU load | `100.0%` | `100.0%` |
| CPU frequency | `4000 MHz` | `4000 MHz` |
| CPU temperature | `59.0°C` | `59.0°C` |
| CPU power (RAPL) | `55.88 W` | `55.72 W` |

### Scenario 3: GPU graphics load (`vkcube` under Wayland)
| Metric | BRT™ TempMon (peak) | Mission Center Magpie |
| :--- | :--- | :--- |
| GPU load (Magpie / Render 3D) | `4.0%` / `6.62%` | `5.0%` |
| GPU VRAM used | `3076.0 MiB` | `3066.4 MiB` |
| GPU power (Card / Chip) | `43.18 W` / `26.98 W` | `43.37 W` / — |
| GPU temperature / GT0 frequency | `57.0°C` / `1200 MHz` | `57.0°C` / `1200 MHz` |

### Scenario 4: OpenVINO inference on Intel Arc B580 (`device="GPU"`)
Run with `uv run --python 3.12 --with openvino --with numpy` (`OV_DEVICES: ['CPU', 'GPU']`, FP16 matrix multiplication `[1, 2048, 2048]`, 1810 iterations in ~10 s):

| Metric | BRT™ TempMon | Mission Center Magpie | Explanation |
| :--- | :--- | :--- | :--- |
| GPU GT0 frequency | `2850 MHz` | `2850 MHz` | Matches (maximum boost) |
| GPU temperature (`pkg` / `mctrl` / `pcie`) | `60°C` / `61°C` / `61°C` | `60°C` / — / — | `pkg` matches |
| GPU power (Card / Chip) | `70.61 W` / `49.42 W` | `70.64 W` / — | Nearly identical (`Δ = 0.03 W`) |
| GPU fan | `240 RPM` | `240 RPM` (via `Fans`) | Started from 0 RPM under load |
| GPU VRAM used | `3217.9 MiB` | `3217.8 MiB` | Nearly identical |
| **GPU load / engines** | Magpie `2.0%`, **Compute `87.45%`**, **Copy `100.0%`**, Render `2.70%` | `2.0%` (GUI warning: *utilization data is missing*) | See below |

> **Why GPU utilization differs during OpenVINO:**
> 1. In Magpie (`platform-linux/src/gpus/mod.rs`), the GPU process list
>    (`nvtop::gpuinfo_refresh_processes`) is refreshed only every 3 polls, and the
>    real Mission Center GUI itself warned: `GPU '0000:03:00.0' utilization data is
>    missing`.
> 2. For the `xe` driver, the nvtop code embedded in Magpie estimates per-process
>    overall load from `drm-cycles-rcs` / gfx and does not expose the compute engine
>    (`ccs`) or copy engine (`bcs`) load in `utilization_percent`.
> 3. The supplemental `GpuExtraCollector` reads all five engine classes (`rcs`,
>    `ccs`, `vcs`, `vecs`, `bcs`) from `/proc/<pid>/fdinfo`, so BRT™ TempMon
>    accurately showed **87.45% Compute** and **100.0% Copy** during OpenVINO.

### Scenario 5: Active NVMe I/O (`nvme0n1`, 350 MiB write + read bypassing page cache)
| Metric (`nvme0n1`) | BRT™ TempMon | Mission Center Magpie |
| :--- | :--- | :--- |
| Busy percentage (`busy_percent`) | `78.15%` | `78.92%` |
| Read throughput (`rx_mb_s`) | `2273.46 MiB/s` | `2295.79 MiB/s` |
| Temperature (`temp_c`) | `43.85°C` | `43.85°C` |
| Average response time | `0.96 ms` | (matches in protocol) |

---

## 2. Resource usage (12-second `psutil` measurement)

| Configuration | Process | Average RSS (MiB) | Max RSS (MiB) | Average CPU (%) | Max CPU (%) |
| :--- | :--- | :---: | :---: | :---: | :---: |
| **BRT™ TempMon (window open)** | `python3` (Qt6 GUI) | `118.94` | `119.13` | `2.92%` | `6.0%` |
| | `tempmon-magpie` (`--minimal-warmup`) | `21.14` | `21.18` | `2.00%` | `3.0%` |
| | **Total BRT™ TempMon (window)** | **`140.08`** | **`140.31`** | **`4.92%`** | — |
| **BRT™ TempMon (tray `--minimized`)** | `python3` (Qt6 tray) | `112.21` | `112.32` | `0.50%` | `2.0%` |
| | `tempmon-magpie` (`--minimal-warmup`) | `21.03` | `21.06` | `1.75%` | `3.0%` |
| | **Total BRT™ TempMon (tray)** | **`133.24`** | **`133.38`** | **`2.25%`** | — |
| **Mission Center (Flatpak)** | `missioncenter` (GTK4) | `172.04` | `172.21` | `5.08%` | `11.0%` |
| | `missioncenter-magpie-glibc` | `73.43` | `74.53` | `5.83%` | `10.0%` |
| | **Total Mission Center** | **`245.47`** | **`246.74`** | **`10.91%`** | — |

**Conclusion:** thanks to `--minimal-warmup` and the absence of startup polling for
processes, services and network, `tempmon-magpie` uses **21.1 MiB RAM versus
73.4 MiB** for the stock Mission Center Magpie (about **3.5x less memory**), and
overall BRT™ TempMon uses **43% less memory** and **2.2-4.8x less CPU** than
Mission Center (in tray mode it totals `2.25%` CPU, with the GUI near `0.50%`).

---

## 3. Reliability, isolation, lifecycle and HDD preservation

| Check | Result | Details |
| :--- | :--- | :--- |
| BRT™ TempMon and Mission Center running simultaneously | **PASS** | Both GUIs and both Magpie backends ran in parallel on independent IPC sockets without conflicts. |
| Automatic recovery after Magpie crash (`SIGKILL`) | **PASS** | After killing `tempmon-magpie`, the GUI automatically started a new instance and continued updating without crashing. |
| Child process cleanup on exit | **PASS** | After closing both windowed and tray modes, no `tempmon-magpie` processes remained (`clean_exit_after_open=true`, `clean_exit_after_tray=true`). |
| Unchanged block counters (`sda`) | **PASS** | `/sys/block/sda/stat` before and after all five scenarios was identical (no extra recorded block reads or writes). This does not establish spindle power state. |
| Windows implementation preserved | **PASS** | `windows-portable/`, `tray_monitor.pyw` and `LibreHardwareMonitorLib.dll` correspond to the original Windows source set (except for the documented portable path/license repairs). |
| Offline Magpie and DEB build reproducibility | **PASS** | `MAGPIE_OFFLINE=1 scripts/build_magpie.sh` rebuilt the binary from cached pinned inputs; `dist/tempmon_2.0.0_amd64.deb` was built and checked with `dpkg-deb`. |
