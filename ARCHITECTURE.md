# BRT™ TempMon Architecture

## 1. Overview

The Linux implementation of BRT™ TempMon uses **Magpie**
(<https://gitlab.com/mission-center-devs/gng>) — the Mission Center hardware
telemetry backend — as its primary source of system telemetry. The GUI and client
are written in Python 3 + Qt6 (`PyQt6`, with automatic fallback to `PySide6`). It
communicates with a dedicated `tempmon-magpie` child process over a local NNG
REQ0/REP0 IPC socket using binary Protobuf (`proto2`).

```text
+-----------------------------------------------------------------------+
|  BRT™ TempMon GUI (Qt6 main thread: window, cards, sparklines, tray)  |
|  - Performs no IPC or sysfs I/O                                       |
|  - Automatic KDE theme detection (light / dark / auto)                |
+----------------------------------+------------------------------------+
                                   | Qt signals / slots (SystemSnapshot)
+----------------------------------v------------------------------------+
|  TelemetryWorker (dedicated QThread)                                  |
|  - Sampling interval configurable (default 1000 ms)                   |
|  - Bounded history ring buffers (`deque`, default maxlen=60)          |
|  - Reduced work while minimized to tray                               |
+-------------------+----------------------------------+----------------+
                    | NNG REQ0/REP0 + Protobuf         | Metrics missing
                    | (ctypes -> libnng 1/2 )          | from Magpie
+-------------------v----------------+   +-------------v----------------+
|  tempmon-magpie (child process)    |   | Supplemental collectors      |
|  - Upstream gng/*.proto schemas    |   | - CpuExtraCollector          |
|  - `--minimal-warmup` flag         |   | - GpuExtraCollector (Xe)     |
|  - Socket: $XDG_RUNTIME_DIR/       |   | - DiskExtraCollector         |
|    tempmon-magpie-<pid>-<rand>.ipc |   |   (no background SMART calls) |
+------------------------------------+   +------------------------------+
```

## 2. Magpie integration and isolation

- **Independent build (`scripts/build_magpie.sh`):**
  Magpie source is pinned to commit `b5339d326cd4a6787db2859a26ec5a110faa83b6`
  (`app-rummage` `26b93b8c6f0de6912f0a17022f7ece76bad87612`, `nvtop`
  `71094a9f7dfbfe7cbe9faebfdf055e580a034283`) in
  `third_party/magpie/VERSION.json`. The built binary `bin/tempmon-magpie` and
  the PCI/USB database `share/hw.db` do not depend on a system or Flatpak
  installation of Mission Center.
- **Minimal change to Magpie (`patches/0001-minimal-warmup-flag.patch`):**
  An optional `--minimal-warmup` CLI flag is added. By default Magpie
  asynchronously warms up `apps`, `services`, `network`, `batteries` and
  `processes` at startup. With `--minimal-warmup`, only `cpu`, `memory`, `disks`,
  `fans` and `gpus` are warmed up, so subsystems BRT™ TempMon does not use are
  not polled at startup or during operation (other polling is strictly driven by
  IPC requests).
- **Isolation from Mission Center:**
  Each `MagpieClient` instance generates a unique IPC address
  `ipc://$XDG_RUNTIME_DIR/tempmon-magpie-<pid>-<rand>.ipc` (falling back to
  `/tmp/tempmon-runtime-<uid>` when `XDG_RUNTIME_DIR` is unavailable) and sets
  `MC_MAGPIE_HW_DB` to the local `share/hw.db`. Mission Center sockets and
  processes are not touched; both applications can run simultaneously.
- **Lifecycle management (`tempmon/magpie_client.py`):**
  - On startup, launches `tempmon-magpie` in a new session (`start_new_session=True`)
    and waits for the socket to become ready (up to 8 s).
  - Magpie also sets `PR_SET_PDEATHSIG = SIGKILL` on Linux to prevent orphans.
  - On timeout or child failure (`NngError` / process exit), the client closes the
    old socket, removes the stale `.ipc` file, restarts `tempmon-magpie` and retries
    the request.
  - On BRT™ TempMon exit, `TelemetryWorker.stop_worker()` sends `SIGTERM` (waiting
    2 s), then `SIGKILL` if needed, and removes the `.ipc` file.

## 3. IPC protocol and schemas

- Original `.proto` schemas from `third_party/magpie/src/types/src/*.proto`
  (`syntax = "proto2"`) are compiled by `scripts/gen_proto.sh` (`protoc`) into
  `tempmon/proto/*_pb2.py` without modifying message definitions.
- Transport: system `libnng.so.1` or `libnng.so.2` through a small `ctypes` wrapper
  (`tempmon/nng_ipc.py`: `nng_req0_open`, `nng_socket_set_ms`, `nng_dial`,
  `nng_send`, `nng_recvmsg`, `nng_msg_free`, socket close).
- Every `optional` `proto2` field is checked with `.HasField(...)` so missing
  sensors are shown as `None` (`N/A`) instead of `0`.

## 4. Collector responsibility boundaries

The Python collectors in `tempmon/collectors/` do not duplicate Magpie metrics and
read **only** fields that are absent from Magpie:

1. `CpuExtraCollector` — per-core temperatures (`coretemp` / `k10temp` / `zenpower`),
   per-thread frequencies (`scaling_cur_freq`), voltage (`in*_input` with an explicit
   label, otherwise `N/A`), and throttling counters (`thermal_throttle/*`).
2. `GpuExtraCollector` — driver `xe` only (plus parent-bridge PCIe `max_link_*` when
   Magpie zeroes them because of an internal PCIe switch such as `03:00.0`):
   - `GTT` (`DRM_IOCTL_XE_DEVICE_QUERY` -> `MEM_REGIONS`,
     `MEM_CLASS_SYSMEM = 0`) when Magpie did not return `total_shared_memory`;
   - engine breakdown (`rcs`, `ccs`, `vcs`/`vecs`, `bcs`) and overall-load fallback
     via `/proc/<pid>/fdinfo` + `gt0/gtidle/idle_residency_ms` when `nvtop` has
     not yet filled `utilization_percent`;
   - additional `xe` temperatures (`vram`, `mctrl`, `pcie`, max `vram_ch_*`),
     separate card (`energy1_input`) and GPU-chip (`energy2_input`) power, `gt0`/`gt1`
     frequencies and C-states, throttle flags, and `pwm1`.
3. `DiskExtraCollector` reads only `queue/rotational`. The bundled Magpie
   binary enables the Cargo feature `tempmon-storage` by default, including
   during warmup. It reads cached UDisks temperatures and resolves the root
   device from mountinfo and sysfs. Partition usage is omitted. Manual SMART
   requests no longer schedule another disk refresh. A previously built
   Magpie executable retains its original polling behavior.
4. The GUI owns `SmartCache` independently of session statistics. A request
   carries a local sequence and device generation through the worker queue.
   Magpie checks the requested diskseq before lookup and after reading UDisks2.
   Optional proto2 fields distinguish partial results and absent properties.
   No table enters the recurring SystemSnapshot or settings file.

## 5. Relocatability

All paths (the `bin/tempmon-magpie` binary, `share/hw.db`, `assets/tempmon.svg`,
and `launch_linux.sh`) are resolved relative to `Path(__file__).resolve()` or
`readlink -f`. There are no hard-coded home-directory paths, hardware model names,
or fixed `card0`/`hwmon3` identifiers in the code. Moving the project directory
does not require code changes.

## 6. Linux localization

The GUI resolves the saved language against QLocale at startup and when applying
settings. English strings in `tempmon/i18n.py` serve as keys for Russian translations.
The GUI reuses the latest valid snapshot to refresh cards and the tray without
restarting the worker or triggering new alerts. Run `python3 -m unittest discover -s tests`
to check message coverage and placeholder consistency.

## 7. Windows implementation (experimental, 2.0.0)

The Windows implementation is independent of the Linux telemetry stack:

- `tray_monitor.pyw` reads LibreHardwareMonitor JSON from
  `http://localhost:8085/data.json` (LHM remote web server enabled).
- `windows-portable/tray_monitor_portable.pyw` loads the bundled
  `LibreHardwareMonitorLib.dll` through pythonnet and queries a `Computer`
  instance directly.
- Both use Python, `psutil`, Pillow and `pywin32`, and render the same
  three-circle CPU/GPU/RAM tray indicator. The Windows code is preserved but
  is not verified by the Linux build and test tooling.
