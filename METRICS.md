# BRT™ TempMon Metrics Reference

All values that are unavailable or unsupported by a sensor are displayed strictly
as `N/A` (they are never replaced with zero or a guess).

## 1. CPU

| Metric | Source | Units | Interval | Notes / fallback |
| :--- | :--- | :--- | :--- | :--- |
| CPU model | Magpie (`Cpu.name`) | string | startup | — |
| Total and kernel load | Magpie (`Cpu.total_usage_percent`, `kernel_usage_percent`) | % | 1 s | Based on `/proc/stat` deltas |
| Per-thread load | Magpie (`Cpu.core_usage_percent[]`) | % | 1 s | Shown in *Details* |
| Current average frequency | Magpie (`Cpu.current_frequency_mhz`) | GHz / MHz | 1 s | — |
| Per-thread frequency | `CpuExtraCollector` (`cpu*/cpufreq/scaling_cur_freq`) | MHz | 1 s (window open) | Shown in *Details* |
| Package temperature | Magpie (`Cpu.temperature_celsius`) | °C | 1 s | `coretemp` / `k10temp` / `zenpower` |
| Per-core temperatures | `CpuExtraCollector` (`/sys/class/hwmon/.../Core *`) | °C | 1 s (window open) | `N/A` when sensor is absent |
| Power (RAPL) | Magpie (`Cpu.power_draw_w`) | W | 1 s | `/sys/class/powercap/intel-rapl:0/energy_uj` |
| CPU voltage | `CpuExtraCollector` (hwmon `in*_input` labelled `vcore`/`core`/`cpu`) | V | 1 s (window open) | Absent on i5-10400F (`coretemp`) -> `N/A` |
| Throttling (thermal / power limit) | `CpuExtraCollector` (`cpu*/thermal_throttle/*_count`) | bool + counters | 1 s (window open) | Activity detected from counter deltas between intervals |
| Frequency profile | Magpie (`frequency_governor`, `frequency_driver`) | string | 1 s | For example `powersave (intel_pstate)` |

## 2. GPU (Intel Arc B580 `xe` extended support; AMD/NVIDIA/i915 through Magpie)

| Metric | Source | Units | Interval | Notes / fallback |
| :--- | :--- | :--- | :--- | :--- |
| Model, vendor/device ID | Magpie (`Gpu.device_name`, `vendor_id`, `device_id`) | string / hex | startup | `share/hw.db` name database |
| Total GPU utilization | Magpie (`Gpu.utilization_percent`), fallback `GpuExtraCollector` | % | 1 s | `nvtop` refreshes GPU processes every 3 polls; when `None`, uses `max(fdinfo)` or `gt0/gtidle` |
| Render/3D, Compute, Video, Copy | `GpuExtraCollector` (`/proc/<pid>/fdinfo` `drm-cycles-{rcs,ccs,vcs/vecs,bcs}`) | % | 1 s (window open) | For non-Xe GPUs, `encoder_percent`/`decoder_percent` comes from Magpie |
| VRAM (used / total) | Magpie (`Gpu.used_memory`, `total_memory`) | GiB / % | 1 s | `DRM_IOCTL_XE_DEVICE_QUERY` (`MEM_CLASS_VRAM`) inside Magpie/nvtop |
| GTT (shared memory) | Magpie (`used_shared_memory`, `total_shared_memory`); for `xe`, `GpuExtraCollector` | GiB / MiB | 1 s (window open) | `DRM_IOCTL_XE_DEVICE_QUERY` with `MEM_CLASS_SYSMEM = 0` |
| GPU package temperature | Magpie (`Gpu.temperature_c`) | °C | 1 s | `xe` `hwmon` `temp2_input` (`pkg`) |
| VRAM, MCtrl, PCIe, max VRAM-channel temperatures | `GpuExtraCollector` (`xe` `hwmon`: `vram`, `mctrl`, `pcie`, `max(vram_ch_0..11)`) | °C | 1 s (window open) | For non-Xe cards -> `N/A` |
| Card power (Card) | Magpie (`Gpu.power_draw_watts`); first-tick fallback `energy1_input` | W | 1 s | Limit from Magpie `max_power_draw_watts` (`power1_crit`) |
| GPU-chip power (Pkg) | `GpuExtraCollector` (`xe` `hwmon` `energy2_input` labelled `pkg`) | W | 1 s | Separate from total card power |
| GPU voltage | `GpuExtraCollector` (`hwmon` `in*_input`) | V | 1 s (window open) | Absent on Intel Arc B580 (`xe`) -> `N/A` |
| GT0 and GT1 (Media GT) frequencies | Magpie (`clock_speed_mhz`, `max_clock_speed_mhz`) + `GpuExtraCollector` (`tile0/gt{0,1}/freq0`) | MHz | 1 s | For `gt0`/`gt1`, uses `act_freq` (or `cur_freq` in RC6) and `rp0_freq`/`max_freq` |
| Fan (RPM and PWM) | Magpie (`Fans` by `hwmon_index` / `fan_speed_percent`) + `GpuExtraCollector` | RPM / % | 1-5 s | `xe` exposes `fan1_input` (0 RPM in passive mode); `pwm1` is absent -> `PWM N/A` |
| PCIe link (current and maximum) | Magpie (`pcie_gen`, `pcie_lanes`) + `GpuExtraCollector` (upstream bridge `max_link_*`) | Gen / lanes | 1 s (window open) | For Arc B580, endpoint `03:00.0` reports `Gen1 x1`, so max comes from upstream bridge `01:00.0` (`Gen4 x8`) |
| GPU throttling | `GpuExtraCollector` (`tile0/gt{0,1}/freq0/throttle/*`) | bool + reasons | 1 s (window open) | `thermal`, `pl1`, `pl2`, `pl4`, `prochot`, `vr_tdc`, `vr_thermalert`, `ratl` |
| GPU processes | Magpie (`Gpu.processes`) + optional `fdinfo` engine percentages | PID, VRAM, % | 1-3 s (when enabled in settings) | Process name from `/proc/<pid>/comm` with caching |

## 3. RAM, Swap and ZRAM

All fields of `magpie.memory.Memory` arrive from Magpie in **bytes** (in
`platform-linux/src/memory.rs`, `/proc/meminfo` values are multiplied by `1024`,
while `/sys/block/zram*/mm_stat` is already in bytes).

- **Used RAM:** `used_bytes = mem_total - mem_available` (matches the standard Linux
  accounting including reclaimable cache and ZFS ARC).
- **Available and total RAM:** `mem_available`, `mem_total`.
- **Swap:** `swap_used = swap_total - swap_free`.
- **ZRAM:** displayed separately (`zram_compr_size` compressed from
  `zram_orig_size`, compression ratio, and `zram_mem_used` physically occupied in
  RAM). **No double counting:** `zram_mem_used` is already part of kernel slab/anon
  pages and is included in `mem_total - mem_available`, so it is not added to
  `used_bytes` again.

## 4. Storage and HDD wake-up policy

| Metric | Source | Units | Notes |
| :--- | :--- | :--- | :--- |
| Disk list, model, type, capacity, system disk | Magpie (`Disk`) | — | Hot-plug discovery via `/sys/block` + `UDisks2` |
| R/W throughput, busy %, response time | Magpie (`rx_speed_bytes_ps`, `tx_speed_bytes_ps`, `busy_percent`, `response_time_ms`) | MiB/s, %, ms | From `/sys/block/*/stat`; does not touch the HDD spindle |
| Temperature | Magpie (`temperature_milli_k / 1000 - 273.15`), passive `DiskExtraCollector` fallback | °C | NVMe from `hwmon`; ATA from cached UDisks2 `SmartTemperature` property |
| Additional NVMe sensors (`Sensor 1`, `Sensor 2`) | `DiskExtraCollector` (`/sys/block/<id>/device/hwmon*/temp*_input`) | °C | Passive `hwmon` reads only |
| SMART attributes and last self-test | Magpie (`DisksRequest.smart`) | — | **Strictly on user click** of the `SMART` button, never polled in the background |

ATA values are interpreted using the units reported by UDisks. An unknown
unit yields N/A. A self-test result describes the last test and does not
establish overall drive health. TempMon starts no self-tests. Some drivers
can reset a drive's sleep timer on temperature reads.
