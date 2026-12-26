# BRT™ TempMon

**Linux 2.1.0** · **Windows 2.0.0 (experimental)** · **Author:** ByReT (FqU) · **Repository:** <https://github.com/root-keeper/BRT-TempMon>

BRT™ TempMon is a lightweight system and hardware monitor with a compact Qt6
interface and system-tray integration. The primary implementation targets modern
Linux desktops and uses a private **Magpie** backend for hardware telemetry. An
experimental Windows implementation is preserved alongside it.

The application runs unprivileged, keeps telemetry processing local, and displays
unavailable readings as `N/A` in English or `н/д` in Russian.

[Install on Debian 13 or 14](#install-or-upgrade-on-debian-amd64) · [Corresponding source](#corresponding-source-for-linux-210) · [Описание и установка на русском](docs/RELEASE_NOTES_2.1.0_RU.md)

<p align="center">
  <a href="docs/screenshots/overview.png"><img src="docs/screenshots/overview.png" width="460" alt="TempMon in dark mode showing CPU and GPU temperatures, memory usage and two drives"></a>
  <br><em>TempMon 2.1.0 on Linux. All screenshots use simulated telemetry.</em>
</p>

<details>
<summary><strong>Screenshot gallery</strong> · Drive diagnostics, alerts, settings and tray</summary>

<p>Open any image at full resolution.</p>
<table>
<tr>
  <td align="center"><a href="docs/screenshots/drive-activity.png"><img src="docs/screenshots/drive-activity.png" width="340" alt="Session totals and a write burst above the 64 MiB/s threshold"></a><br>Drive statistics and write burst · Light</td>
  <td align="center"><a href="docs/screenshots/settings-ru.png"><img src="docs/screenshots/settings-ru.png" width="280" alt="Russian settings for polling, temperature thresholds and desktop notifications"></a><br>Settings in Russian · KDE Breeze Light</td>
</tr>
<tr>
  <td align="center"><a href="docs/screenshots/smart-nvme.png"><img src="docs/screenshots/smart-nvme.png" width="255" alt="NVMe spare capacity, wear, temperature sensors and error counts"></a><br>NVMe SMART · Dark</td>
  <td align="center"><a href="docs/screenshots/smart-sata.png"><img src="docs/screenshots/smart-sata.png" width="365" alt="SATA SSD health and normalized ATA attributes"></a><br>SATA SMART · KDE Breeze Light</td>
</tr>
<tr>
  <td align="center"><a href="docs/screenshots/write-warnings.png"><img src="docs/screenshots/write-warnings.png" width="350" alt="Write warning mode, sensitivity and thresholds for two time windows"></a><br>Write monitoring and notifications</td>
  <td align="center"><a href="docs/screenshots/tray-menu.png"><img src="docs/screenshots/tray-menu.png" width="350" alt="Tray menu with live readings and diagnostic export"></a><br>Tray menu and diagnostic export</td>
</tr>
</table>

<p align="center">
  <a href="docs/screenshots/tray-cool.png"><img src="docs/screenshots/tray-cool.png" width="64" alt="Green tray icon at low temperatures"></a> &nbsp;
  <a href="docs/screenshots/tray-warm.png"><img src="docs/screenshots/tray-warm.png" width="64" alt="Amber tray icon at warmer temperatures"></a> &nbsp;
  <a href="docs/screenshots/tray-hot.png"><img src="docs/screenshots/tray-hot.png" width="64" alt="Red tray icon at high temperatures"></a>
  <br>CPU (C) and GPU (G) temperatures with RAM usage (R)
</p>
</details>

## Linux disk statistics

Open **Drives → Statistics** (**Накопители → Статистика**) on any drive.
Each row expands independently. **Reset** asks for confirmation and starts a
new session for that device with the next fresh sample. Kernel counters and
other devices are unaffected. Statistics live in memory only, including while
the window is hidden.

* Session bytes count completed block transfers. Kernel totals cover the period
  since device registration or counter reset. SMART Host Writes can cover a
  different period or several namespaces. Neither measures internal NAND writes.
* Min and max describe polling intervals, including idle intervals. Averages
  are time weighted. Busy estimates time with outstanding I/O. Coverage shows
  how much observation time contributed to rates and busy separately.
* After sleep or a lost sample, confirmed counter differences can still count
  toward session bytes. Gaps contribute no speed or busy observations.
* Each row represents an OS-visible block device. Stacked layers, partitions
  and unverified identities are excluded from accumulation. Paths to the same
  storage can be ambiguous. There is no machine-wide sum.

Use the bundled Magpie sources with the default `tempmon-storage` feature.
The optional proto2 extension requires a matching backend and Linux
`diskseq` for session statistics. Older backends retain basic telemetry.

### De-identified diagnostic export

Right-click the tray icon and open **De-identified diagnostic export**
(**Обезличенный диагностический экспорт**). Pick one drive or **All drives**.
Review the JSON under Details before saving. The file captures the selection
at that moment, even if a drive disconnects while the save dialog is open.
TempMon uses RAM only for the snapshot, including any previously requested
SMART data. It never refreshes SMART for export.

The file can still identify a system indirectly through model, capacity,
time and usage. Review it before sharing. Choosing a location can wake a
drive. Use a regular file in a trusted directory without symbolic links.
New files require a filesystem supporting hard links.
See the [schema and safety notes](docs/storage-export.md) and
[synthetic example](docs/storage-example.json).

### Passive write warnings

Open **Settings → Drive write warnings**. The default is **Off**. **Card only**
keeps indications inside TempMon. **Card and system alerts** also requires
**Enable system alerts**. Your desktop may retain notifications in its history.
Each eligible drive can notify once per episode, at least ten minutes apart
or longer if the configured alert cooldown is longer.

| Sensitivity | 30 s minimum (MiB/s) | Factor | Minute minimum (MiB/s) | Factor |
| --- | ---: | ---: | ---: | ---: |
| Low | 128 | 12 | 16 | 6 |
| Normal | 64 | 8 | 8 | 4 |
| High | 16 | 4 | 2 | 2 |

These experimental values control notifications and have no safety significance.
A burst requires two successive samples whose 30-second averages reach the
threshold. Sustained writes require 8 of 10 complete minutes at or above the
minute threshold. Each threshold uses the higher of its minimum and its factor
times the median of up to 60 eligible earlier minutes. Until 15 eligible minutes
are available outside the ten-minute window, only the minimum applies.

Edit individual fields or restore the profile. Empty fields inherit defaults.
**Drives → Statistics → Drive thresholds** overrides individual fields for
one generation in memory until removal, disabling detection or exit. Changes
to effective thresholds clear that drive’s windows and learning. Statistics
reset also clears learning. Neither action cancels a notification cooldown.

Gaps and intervals longer than 1.5 polling periods break coverage. Repeated
gaps can prevent detection. Backups, builds and buffered writes can trigger
warnings. Slow writes and short spikes can go undetected. The observations
cannot establish cause, usefulness, process identity or SSD wear. TempMon
never limits writes or controls processes and makes no extra SMART requests.

## What's new in Linux 2.1.0

The tray identifies the hottest GPU and flags stale readings. Temperature
alerts work independently for each GPU. TempMon limits detailed GPU and fan
polling while you work. Use **Drives → Statistics** to compare read and write
rates with session totals. **Details → SMART** shows available NVMe wear,
spare capacity and ATA attributes from UDisks2. Enable write warnings to
detect bursts and sustained activity. Export a JSON snapshot from the tray
to investigate a drive without sharing direct identifiers. See the [changelog](CHANGELOG.md).

### Language

Open **Settings → Language** (or **Настройки → Язык**), choose **System default**,
**English** or **Русский**, and click **OK**. System default uses Russian for
Russian locales and English for all others. Existing 2.0.0 configurations
default to the system language. TempMon saves the choice in
`~/.config/tempmon/config.json` or the corresponding XDG configuration directory.

### Install or upgrade on Debian (amd64)

Check `/etc/os-release` for the Debian codename and run `dpkg --print-architecture`.
These packages support **amd64**. From the [GitHub releases](https://github.com/root-keeper/BRT-TempMon/releases),
download **one** 2.1.0 DEB for your system and the accompanying `SHA256SUMS`.
The two builds have the same package name and version (`tempmon` 2.1.0-1)
but contain separately compiled Magpie executables.

If upgrading, quit TempMon from the tray first. Your 2.0.0 and 2.0.1 settings are preserved.
Run the matching commands in your download directory.

**Debian 13 (Trixie)**

```bash
grep -F '  tempmon_2.1.0_amd64_debian13.deb' SHA256SUMS | sha256sum -c - &&
    sudo apt install ./tempmon_2.1.0_amd64_debian13.deb
```

**Debian 14 (Forky)**

```bash
grep -F '  tempmon_2.1.0_amd64_debian14.deb' SHA256SUMS | sha256sum -c - &&
    sudo apt install ./tempmon_2.1.0_amd64_debian14.deb
```

Launch **BRT™ TempMon** from
the application menu or run `tempmon` as your regular user. Use `tempmon --minimized`
to start in the tray. To repair an
autostart entry created by the 2.0.0 Debian package, disable autostart in
Settings, save, then enable it again.

To uninstall, disable autostart, quit TempMon and run `sudo apt remove tempmon`.
Your personal settings remain in the XDG configuration directory.

### Corresponding source for Linux 2.1.0

Both Debian builds use the same [source archive](https://github.com/root-keeper/BRT-TempMon/releases/download/v2.1.0/tempmon-2.1.0-source.tar.xz).
Download it with [SHA256SUMS](https://github.com/root-keeper/BRT-TempMon/releases/download/v2.1.0/SHA256SUMS).
The archive includes the offline Cargo inputs and records the tested revision in
`SOURCE_COMMIT`. Follow [REBUILD.md](REBUILD.md) to verify the internal manifests,
build offline or relink with a modified udisks2 library.

## Real-world use case

TempMon helped its author notice persistent disk activity in KDE Plasma.
Separate diagnostic tools were used to investigate the cause, reproduce the
problem and evaluate fixes. See [KDE bug 522615](https://bugs.kde.org/show_bug.cgi?id=522615).

## Features

### Linux (primary)

- **System tray:** HiDPI three-circle gradient indicator (`C` CPU, `G` GPU, `R` RAM),
  compact tooltip, and over-temperature / RAM threshold notifications.
  If a telemetry request fails, an amber exclamation mark replaces the circles.
  The tooltip and tray menu mark the last readings as stale and show their age
  in seconds, updated on each retry. Before the first successful reading, they
  show “No data”. Cached readings never trigger alerts. Live indicators and
  alert checks resume automatically when telemetry returns.
- **CPU:** model, total load, per-thread load and frequency, package and
  per-core temperatures, RAPL power, throttling status, voltage (when exposed by
  hwmon), and frequency governor/driver profile.
- **GPU:** Intel Xe extended telemetry plus driver-dependent readings through
  Magpie. Shows overall load and separate Render/3D, Compute, Video and Copy
  activity; VRAM and GTT; GPU, VRAM, memory-controller, PCIe and VRAM-channel
  temperatures; card and GPU-chip power; GT0/GT1 frequencies; fan speed; current
  and maximum PCIe link; throttle reasons; and optional GPU processes.
  Each expanded card requests its own details. Collapsed cards keep the summary
  and history, including Xe fallback readings for load, frequency, power and GTT.
  With the window hidden, temperature checks continue for every GPU at the
  configured update interval. TempMon skips supplemental Xe fdinfo scans and
  fan requests in this mode.
- **Fans:** while the window is open, TempMon checks the fan list on the slow
  interval (five seconds by default), even when the previous list was empty.
  A failed fan request leaves the current CPU and GPU readings available for
  temperature alerts.
- **Memory:** used / available / total RAM, Swap, and ZRAM compression statistics
  without double-counting compressed pages.
- **Storage:** physical disks (NVMe, SSD, HDD, USB) discovered in real time with
  model, type, capacity, read/write throughput, busy percentage, response time and
  temperature. Open **Details → SMART** to request drive attributes on demand.
  The bundled backend uses cached UDisks2 temperatures and kernel counters.
  It skips disk hwmon probes and filesystem usage scans. Temperature may be
  unavailable or stale. HDD standby behavior has not been verified.
- **Interface:** compact cards, progress bars, optional history sparklines,
  expandable *Details* sections, automatic light/dark theme detection for KDE,
  configurable update interval and alert thresholds, XDG-compliant settings, and
  Wayland HiDPI support.
- **Isolation and reliability:** each instance launches its own Magpie child process
  on a private NNG IPC socket, automatically restarts it after a crash, and can run
  simultaneously with Mission Center without sharing its sockets or processes.

### SMART and drive information

Expand **Drives → Details** and click **SMART** next to a drive. The button
appears when Magpie reports a SMART interface. The available data depends on
UDisks2, device support, permissions and any USB bridge. TempMon uses the
bundled Magpie backend and does not require smartmontools.

The first click reads the UDisks2 cache. Reopening the dialog shows the last
reading in RAM. **Read again** requests another snapshot. TempMon never
schedules a SMART update or starts a self-test. A drive can still be managed
independently by UDisks2. The source update time and local receipt time can
differ. A reading is marked stale after one hour, on lost telemetry, a failed
reread or a source change during collection. Unknown source age is shown
explicitly. A detected device replacement clears its snapshot.

- **NVMe** shows the UDisks2 Critical Warning list, available spare and its
  threshold, and the manufacturer's estimate of endurance consumed. This
  estimate can exceed 100% and does not predict failure. Only the composite
  temperature is compared to the warning and critical thresholds. Additional
  sensors keep their slot numbers when supported by Magpie.
- **SMART Host Reads/Writes** are estimated lifetime controller bytes and may
  span namespaces. Keep these separate from kernel counters, TempMon session
  totals and physical NAND writes. Controller busy time, power cycles, unsafe
  shutdowns, media errors and error log entries are independent counters.
- **ATA** separates SmartFailing from the last self-test result. The scrollable
  table shows normalized, worst and threshold values, hexadecimal flags and
  interpreted values where units are known. Vendor-specific meanings vary.
- Missing fields show N/A. A partial response can still contain useful values.
  Older Magpie binaries lack the extended fields and cannot confirm sensor
  positions or check a device generation during a request.

### Known limitations and testing

- Sensor coverage varies by hardware, driver and permissions. Extended GPU
  details are specific to Intel `xe`. Each GPU has its own temperature alert
  cooldown. The tray identifies the hottest GPU reporting a temperature.
  If all temperatures are unavailable, it shows one GPU’s other metrics
  with N/A for temperature.
- A desktop with a working system tray is needed for tray controls.
- Desktop checks used KDE Plasma on Wayland on Debian Forky, a Core i5-10400F,
  one Arc B580 (Xe), Samsung 970 EVO Plus, Kingston SHFS37A and WD10EZEX.
  Cached NVMe and ATA readings were available on this machine. Multiple GPUs
  were simulated. Other GPUs, USB bridges, RAID, hotplug and suspend/resume
  have not been verified on hardware for this release.
- [Earlier benchmarks](TESTS.md) describe 2.0.0 only.

### Windows 2.0.0 (experimental)

Two original Windows tray implementations are kept in the repository:

- `tray_monitor.pyw` — classic implementation that reads LibreHardwareMonitor's
  remote web-server JSON (`http://localhost:8085/data.json`).
- `windows-portable/tray_monitor_portable.pyw` — portable implementation that loads
  the bundled `LibreHardwareMonitorLib.dll` in-process through pythonnet.

The Windows code and runtime assemblies are preserved for reference and future
work, but are not tested for Linux 2.1.0. See
[WINDOWS_LHM.md](WINDOWS_LHM.md).

## Architecture

```text
Qt6 GUI (window, cards, sparklines, tray)
        │  snapshots via Qt signals
        ▼
TelemetryWorker (QThread)
        ├── private tempmon-magpie child process
        │     NNG REQ0/REP0 + Protobuf over a per-instance IPC socket
        └── supplemental Python collectors for metrics absent from Magpie
              CPU extra (sysfs hwmon / cpufreq / thermal_throttle)
              GPU extra (Intel xe DRM / sysfs / proc fdinfo)
              Disk extra (passive sysfs only)
```

Magpie is built from pinned source, patched only with the optional
`--minimal-warmup` flag so unused subsystems (apps, services, network, batteries,
processes) are not polled at startup. The backend and its PCI/USB name database
(`hw.db`) do not depend on an installed Mission Center or Flatpak package. The
Linux implementation never uses LibreHardwareMonitor.

For details, see:

- [ARCHITECTURE.md](ARCHITECTURE.md) — components, IPC, collector boundaries, relocatability
- [METRICS.md](METRICS.md) — metric sources, units and fallbacks
- [TESTS.md](TESTS.md) — **2.0.0** benchmarks and reliability results with raw data
- [WINDOWS_LHM.md](WINDOWS_LHM.md) — experimental Windows implementation and LibreHardwareMonitor

## Project layout

| Path | Purpose |
| :--- | :--- |
| `tempmon_linux.py`, `launch_linux.sh` | Relocatable Linux entry point |
| `tempmon/` | Qt6 UI, telemetry engine, Magpie IPC client, collectors, generated Protobuf bindings |
| `tests/` | Offline Qt, localization, lifecycle and telemetry regression tests |
| `scripts/` | Pinned Magpie build, Protobuf regeneration, DEB packaging and benchmark utilities |
| `third_party/magpie/` | Pinned Magpie source snapshot, local patch, version pins and notices |
| `assets/`, `integration/` | Icon and example desktop integration files |
| `tray_monitor.pyw`, `bat.bat` | Classic Windows tray implementation |
| `windows-portable/` | Portable Windows implementation, build spec, setup scripts and DLLs |

Build outputs (`bin/`, `share/`, `dist/`, Cargo `target/`) are not committed; generate
them from the pinned inputs as described below.

## System requirements

### Linux

The packaged targets are Debian 13 (Trixie) and Debian 14 (Forky) on amd64.
Other Linux distributions require equivalent libraries and kernel interfaces
and have not been verified for 2.1.0.

Runtime packages for running from source on Debian 13 and 14:

```bash
sudo apt install python3 python3-pyqt6 python3-protobuf libdrm2 libudev1 libgbm1 qt6-wayland
# Debian 13
sudo apt install libnng1
# Debian 14 (use this instead of libnng1)
sudo apt install libnng2
```

`PySide6` is supported as a fallback when `PyQt6` is unavailable. Python 3.11 or
newer is required. Kernel sysfs (`hwmon`, `cpufreq`, `powercap`, `thermal_throttle`),
DRM and `/proc` interfaces are used read-only. The extended Intel GPU collector is
specific to the `xe` driver; other GPUs rely on Magpie/nvtop telemetry.

Additional packages for building Magpie, regenerating Protobuf modules, or building
the Debian package on either target:

```bash
sudo apt install build-essential dpkg-dev git patch cmake ninja-build pkg-config protobuf-compiler \
    libdrm-dev libudev-dev libgbm-dev rsync
```

Use Rust **1.97.0** with Cargo on both targets, as in BRT™ Build. If you use
rustup, run `rustup toolchain install 1.97.0 --profile minimal` and
`export RUSTUP_TOOLCHAIN=1.97.0` in the build shell. The default Trixie
compiler is too old for the locked dependencies.

### Windows

Experimental only. The Windows implementations require Python 3.11
(with `pythonw`), `psutil`, Pillow and `pywin32`. The classic version additionally
requires `requests` and a running LibreHardwareMonitor remote web server on port
8085. The portable version requires `pythonnet` and the bundled
`LibreHardwareMonitorLib.dll`. No Windows binaries are built or executed by the
Linux build scripts.

## Installation and running from source (Linux)

```bash
git clone https://github.com/root-keeper/BRT-TempMon.git
cd BRT-TempMon

# Build the pinned Magpie backend and its hw.db database.
# Produces bin/tempmon-magpie and share/hw.db.
./scripts/build_magpie.sh

# Run BRT™ TempMon (optionally start minimized to the tray).
./launch_linux.sh
./launch_linux.sh --minimized
```

The first Magpie build needs network access to fetch pinned Cargo crates and the
pinned nvtop source tarball (verified against its SHA-256 in
`third_party/magpie/VERSION.json` and `nvtop.json`). With the source archive or verified inputs in inputs/,
`MAGPIE_OFFLINE=1 ./scripts/build_magpie.sh` builds without network access. See [REBUILD.md](REBUILD.md).

### User-level installation (no root)

After building Magpie, choose one installation command below. The desktop
entries point to this checkout, so keep it in place. The uninstall commands
apply only to this user-level integration.

```bash
./install_linux.sh              # application menu entry and icon
./install_linux.sh --autostart  # also enable KDE Plasma autostart (--minimized)
./uninstall_linux.sh            # keep settings in ~/.config/tempmon
./uninstall_linux.sh --purge-config
```

### Build and install the Debian package locally

Use separate amd64 environments and clean source trees for Trixie and Forky.
For example, use rootless Podman with `debian:trixie` and `debian:forky`.
Install the build tools above inside each environment, then build Magpie there.
Keep Cargo targets and the generated binaries separate. The following commands
run in a build directory without spaces (for example, /work) with Rust 1.97.0 active.

`scripts/build_deb.sh` requires the generated `bin/tempmon-magpie` and
`share/hw.db`, plus `rsync`, `dpkg-shlibdeps` and `dpkg-deb`:

```bash
export CARGO_BUILD_JOBS=2
CFLAGS="-ffile-prefix-map=$PWD/=" ./scripts/build_magpie.sh
python3 -m unittest discover -s tests -v
./scripts/build_deb.sh
dpkg-deb --info dist/tempmon_2.1.0_amd64.deb
```

Copy each output to a separate file with the distribution suffix shown above.
To install or remove the local build on a matching system:

```bash
sudo apt install ./dist/tempmon_2.1.0_amd64.deb
sudo apt remove tempmon
```

The Debian package and internal identifiers remain `tempmon` for compatibility with
2.0.0 installations, settings (`~/.config/tempmon`), desktop file names and IPC
paths. The user-visible application name is BRT™ TempMon.

### GitHub Actions

The **BRT™ Build** workflow calls
[BRT-Build v1](https://github.com/root-keeper/BRT-Build/releases/tag/v1.0.0).
A manual run asks for Debian 13 or Debian 14 and builds one x86-64 DEB in that
environment. Debian 13's packaged rustc 1.85 cannot compile the locked Magpie
crates, so the workflow installs Rust 1.97.0 and then runs
`scripts/build_magpie.sh` and `scripts/build_deb.sh`. It then
packs the same install tree: `/usr/bin/tempmon`, the private Magpie files,
`hw.db`, the desktop entry, the icon, and the license documents under
`/usr/share/doc/tempmon`. Shared-library dependencies are detected from the
Magpie executable. Python, Qt6, Protobuf, and NNG stay explicit:
`python3 (>= 3.11)`, `python3-pyqt6`, `python3-protobuf`, and either `libnng1` (Trixie) or `libnng2` (Forky).
`libdrm2` stays explicit as well: Magpie reaches DRM through `libgbm1` and does
not link `libdrm.so.2` directly.

AppImage, RPM, ARM64, and Windows are not selected. Publishing is disabled. Local release builds use separate rootless Podman environments.

### Rebuilding generated files

- **hw.db** is generated deterministically from the pinned `.hwdb` files by
  `scripts/build_magpie.sh` (via
  `third_party/magpie/src/platform-linux/hwdb/generate_hwdb.py`).
- **Protobuf bindings** in `tempmon/proto/` can be regenerated from Magpie's
  original `.proto` schemas with `./scripts/gen_proto.sh` (requires `protoc`).
- **Pinned inputs:** Magpie commit and embedded nvtop commit/hash are recorded in
  `third_party/magpie/VERSION.json`; Rust dependencies are locked by
  `third_party/magpie/src/Cargo.lock`, and the build uses `cargo build --locked`.
  The only local Magpie modification is
  `third_party/magpie/patches/0001-minimal-warmup-flag.patch`.

## Running the Windows implementation (experimental)

```powershell
# Classic implementation (requires LibreHardwareMonitor web server on port 8085)
python -m pip install psutil pillow pywin32 requests
pythonw tray_monitor.pyw
# or run bat.bat (requires pythonw on PATH)

# Portable implementation (loads LHM in-process via pythonnet)
cd windows-portable
python -m pip install pythonnet psutil pillow pywin32
pythonw tray_monitor_portable.pyw
```

To build the portable executable, install PyInstaller and run
`pyinstaller tray_monitor_portable.spec` from `windows-portable/`; the spec bundles
the DLLs into `windows-portable/dist/`. `windows-portable/setup.bat` (elevated) runs
`setup.ps1` to register a logon scheduled task for that executable.

## License and attribution

BRT™ TempMon's own source code and documentation are licensed under the GNU
General Public License, version 3 or (at your option) any later version
(**SPDX: GPL-3.0-or-later**). Copyright (c) 2026 **ByReT (FqU)**. The official
GPLv3 text is in [LICENSE](LICENSE); the version-or-later notice is in
[COPYRIGHT](COPYRIGHT). The project is based on the TempMon project and is
authored and maintained by **ByReT (FqU)**.

The Debian packages install the component index at
`/usr/share/doc/tempmon/COMPONENTS.txt`. It includes the MIT text for
drm-fourcc and the MPL-2.0 notices for UPower. The source archive includes
the editable UPower files and udisks2 sources under LGPL-2.1.

Third-party components retain their original licenses and copyrights and are not
relicensed by BRT™ TempMon. Magpie and its bundled nvtop component are licensed
under GPL-3.0-or-later. The hardware database includes the upstream texts for
GPLv2 and LGPLv2.1, with linux-hardware.org Wi-Fi name data under
CC BY 4.0. LibreHardwareMonitor is licensed under MPL-2.0 and is used only by the
experimental Windows implementation. Full notices and license texts are in
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md),
[third_party/magpie/THIRD_PARTY_NOTICES.md](third_party/magpie/THIRD_PARTY_NOTICES.md),
[third_party/LibreHardwareMonitor/](third_party/LibreHardwareMonitor/) and
[third_party/windows/NOTICE.md](third_party/windows/NOTICE.md).
