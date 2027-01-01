# Source Provenance

**Repository:** <https://github.com/root-keeper/BRT-TempMon>
**Author & Maintainer:** ByReT (FqU)
**License:** `GPL-3.0-or-later` (see [LICENSE](../LICENSE), [COPYRIGHT](../COPYRIGHT), and [THIRD_PARTY_NOTICES.md](../THIRD_PARTY_NOTICES.md))
**Git Object Format:** SHA-256

---

## 1. Project Lineage

1. **Windows Heritage (Experimental):**
   - Original Windows tray monitor (`tray_monitor.pyw`, `bat.bat`, `windows-portable/`, `LibreHardwareMonitorLib.dll`) backed by LibreHardwareMonitor (`MPL-2.0`).
   - Preserved alongside the Linux implementation at Windows `2.0.0` experimental status.
2. **Pre-Magpie Linux Prototype (Archived locally):**
   - Single-file PySide6 direct-`sysfs`/`hwmon`/`procfs` monitor (`tempmon_linux.py`, originally developed on Fedora). Archived outside Git as historical context (`TempMon_legacy`, 40 KiB).
3. **Magpie-Backed Linux Rewrite (`v2.0.0`, `5382a33`):**
   - Introduced on `2026-12-15` (`f79986a`..`5382a33`) using Mission Center's **Magpie** Rust daemon (`gng`) over private NNG REQ/REP + Protobuf IPC, with minimal Python collectors for Intel `xe` GPU metrics, CPU RAPL/throttling, and passive disk metadata.
   - Packaged for Debian 13 (Trixie) and Debian 14 (Forky) via `BRT-Build` (`brt-build.yml`, `scripts/build_deb.sh`).
4. **Linux `v2.0.1` (`cbc7b06`, PR #1 / `feat/i18n-en-2.0.1`):**
   - Added English/Russian UI localization, NNG 1 & NNG 2 compatibility across Debian 13/14, non-finite sensor filtering, safer desktop/lifecycle cleanup, and Intel `xe` transient read resilience.
5. **Linux `v2.1.0` (`d7c0268`, PR #2 / `dev/2.1.0`):**
   - Added multi-GPU thermal alerts, stale-telemetry/connection-loss tray indication, GPU/fan polling optimization, power-conscious passive storage polling, per-device in-memory session I/O statistics, extended NVMe/ATA SMART diagnostics, passive write-anomaly detector & alerts, de-identified diagnostic JSON export, offline reproducible corresponding-source staging, and license/notice hardening.
6. **Documentation Gallery Update (`5bf2a46`, PR #3 / `docs/linux-210-screenshots`):**
   - Added simulated-telemetry Linux 2.1.0 screenshots under `docs/screenshots/` and updated `README.md`.

---

## 2. Pinned Upstream Components

Recorded in [third_party/magpie/VERSION.json](../third_party/magpie/VERSION.json):

| Component | Upstream Source | Pinned Revision / Version | License |
| --- | --- | --- | --- |
| **Magpie (`gng`)** | `https://gitlab.com/mission-center-devs/gng.git` | `b5339d326cd4a6787db2859a26ec5a110faa83b6` (`v1.2.0`) | `GPL-3.0-or-later` |
| **app-rummage** (Magpie submodule) | `https://gitlab.com/mission-center-devs/app-detection.git` | `26b93b8c6f0de6912f0a17022f7ece76bad87612` | `GPL-3.0-or-later` |
| **nvtop** (embedded in Magpie) | `https://github.com/Syllo/nvtop/archive/71094a9f7dfbfe7cbe9faebfdf055e580a034283.tar.gz` | `71094a9f7dfbfe7cbe9faebfdf055e580a034283` (`sha256: a6f3df56...`) | `GPL-3.0-or-later` |
| **Hardware database (`hw.db`)** | Built deterministically from pinned `.hwdb` sources via `generate_hwdb.py` | Generated at build time | `GPL-2.0-only`, `LGPL-2.1-or-later`, `CC-BY-4.0` (Wi-Fi names) |
| **LibreHardwareMonitor** (Windows only) | Upstream binary DLL (`third_party/LibreHardwareMonitor/`) | Bundled for experimental Windows port | `MPL-2.0` |

Rust dependencies are locked in `third_party/magpie/src/Cargo.lock` and built with `cargo build --locked`. Package notices and component inventories (`COMPONENTS.txt`, `THIRD_PARTY_NOTICES.md`) are generated from locked Cargo and native sources.

---

## 3. Local Magpie Patch Series

All local modifications to upstream Magpie live as tracked patches in `third_party/magpie/patches/`:

| Patch | Size | Purpose |
| --- | --- | --- |
| `0001-minimal-warmup-flag.patch` | 1.8 KiB | Adds `--minimal-warmup` CLI flag so TempMon skips unneeded Mission Center warmup overhead. |
| `0002-tempmon-storage.patch` | 66.1 KiB | Passive storage polling profile (`tempmon-storage` feature), validated block I/O samples with `(boot_id, diskseq, dev)` generation checks, and extended NVMe/ATA SMART diagnostics from UDisks2 without active polling or `SmartUpdate`. |
| `0003-reply-ownership.patch` | 3.1 KiB | Keeps NNG reply buffers safely owned across both successful and failed sends. |
| `0004-telemetry-profile.patch` | 6.6 KiB | Restricts Magpie dispatch to telemetry requests, enforces request size bounds (including `REQ0` header), and preserves transport state after refusals. |
| `0005-offline-native.patch` | 5.1 KiB | Freezes offline native inputs and rebuilds `nvtop` from its verified local archive without network fetches. |

> **Documentation note:** `README.md` currently still mentions `0001-minimal-warmup-flag.patch` as the only local Magpie patch under "Rebuilding generated files". All five patches listed in `third_party/magpie/VERSION.json` are active in `2.1.0` and verified by `tests/check_sources.sh` / `tests/check_offline.sh`.

---

## 4. Published GitHub Release Artifacts (Verified SHA-256)

| Release Tag | Commit | Published Assets | Local Verification |
| --- | --- | --- | --- |
| `v2.0.0` | `5382a33` | `BRT-TempMon-Windows-x64.exe`, `tempmon_2.0.0_debian-13_amd64.deb`, `tempmon_2.0.0_debian-14_amd64.deb`, `.buildinfo.txt`, `SHA256SUMS.txt` | Local copies in `$HOME/Проекты/realese/` match GitHub asset digests byte-for-byte. |
| `v2.0.1` | `cbc7b06` | `tempmon_2.0.1_amd64_debian13.deb`, `tempmon_2.0.1_amd64_debian14.deb`, `SHA256SUMS` | Local copies in `RELEASE/2.0.1/` match GitHub asset digests byte-for-byte. |
| `v2.1.0` | `d7c0268` | `tempmon_2.1.0_amd64_debian13.deb`, `tempmon_2.1.0_amd64_debian14.deb`, `tempmon-2.1.0-source.tar.xz`, `RELEASE_NOTES_2.1.0.md`, `RELEASE_NOTES_2.1.0_RU.md`, `SHA256SUMS` | Local copies in `RELEASE/2.1.0-3330f07/` match GitHub asset digests byte-for-byte; installed `/usr/lib/tempmon/tempmon-magpie` matches Debian 14 `.deb` payload (`sha256: 736d5f1a...`). |

---

## 5. Private Local Context (Kept Outside Git)

The parent workspace holds non-public engineering records from the 2.0.1 and 2.1.0 cycles: `HANDOFF/` (29 internal engineering/audit documents), `BENCHMARK_2.1.0/` (hardware probes and benchmark CSV/JSON), `v3.md` (read-only v3 improvement study), `ENGINEERING_REVIEW.md`, `IMPLEMENTATION_REPORT.md`, and `.codex-attachments/` (external Debian packaging audit). These remain outside Git per repository privacy hygiene (`Keep HANDOFF private`).
