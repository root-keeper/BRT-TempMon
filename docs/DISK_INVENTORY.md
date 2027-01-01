# Disk Inventory and Cleanup Plan

**Audit & Cleanup Date:** 2027-01-01
**Filesystem:** Btrfs (`compress=zstd:3`, SSD) on root/home partition
**Status:** Authorized cleanup completed for `BUILD/`, `RELEASE/`, `BRT-Portfolio/BRT-TempMon`, 5 `v2.0.0` duplicates, and ignored canonical-repo leftovers. `$HOME/Проекты/TempMon` (mounted subvolume `/@tempmon_magpie_target`) intentionally retained for separate Btrfs reorganization.

---

## 1. Classification Rules

- **Category A (Unique Data):** Source code, Git history, local private engineering audits/benchmarks, v3 study, historical pre-Magpie archive, and diagnostic samples. **Must preserve.**
- **Category B (Reproducible / Superseded Data):** Rust/Podman compilation trees (`target/`, staging roots), intermediate release candidates, duplicated `.deb`/`.tar.xz` binaries already hosted on GitHub Releases, and outdated duplicate repo copies with zero unique commits. **Candidates for future authorized cleanup.**
- **Category C (Active Installed App & User Data):** Installed Debian package `tempmon 2.1.0-1`, running processes, desktop/autostart entries, and user preferences. **Never modify or remove during repository cleanup.**

---

## 2. Category A — Unique Data (Keep)

| Path (anonymized) | Logical `du` | Subvolume | Contents & Reason to Keep |
| --- | --- | --- | --- |
| `$HOME/ai/codex/TempMon English version 2.1.1/BRT-TempMon` | 24 MiB | `/@home` | Canonical SHA-256 Git repository (cleaned of ~3.8 MiB ignored `share/`, `.superpowers/`, `__pycache__/`). |
| `$HOME/ai/codex/TempMon English version 2.1.1/QA_EVIDENCE_2.0.1_2.1.0.tar.zst` | 429 KiB | `/@home` | Compact local archive of 395 unique QA logs, scripts, diffs, manifests, and release notes extracted from `BUILD/` and `RELEASE/` prior to deletion (`sha256: eee2384c...`, private/outside Git). |
| `$HOME/ai/codex/TempMon English version 2.1.1/HANDOFF` | 504 KiB | `/@home` | 29 private engineering, security, license, and storage-subsystem reports. |
| `$HOME/ai/codex/TempMon English version 2.1.1/BENCHMARK_2.1.0` | 1.1 MiB | `/@home` | Benchmark harness, `runs.csv`, JSON probes, hardware comparison logs. |
| `$HOME/ai/codex/TempMon English version 2.1.1/v3.md` | 20 KiB | `/@home` | Read-only v3 architectural improvement study (`2026-12-30`). |
| `$HOME/ai/codex/TempMon English version 2.1.1/ENGINEERING_REVIEW.md` | 49 KiB | `/@home` | Pre-2.0.1 Linux engineering review. |
| `$HOME/ai/codex/TempMon English version 2.1.1/IMPLEMENTATION_REPORT.md` | 18 KiB | `/@home` | 2.0.1 implementation report. |
| `$HOME/ai/codex/TempMon English version 2.1.1/.codex-attachments` | 88 KiB | `/@home` | External Debian packaging audit (`BRT-TempMon_Debian_Audit_2026-12-26.md`). |
| `$HOME/ai/archive/TempMon_legacy` | 40 KiB | `/@home` | Historical pre-Magpie single-file Fedora PySide6 prototype. |
| `$HOME/ai/tempmon-20261226-142227Z.json` | 8 KiB | `/@home` | Live 2.1.0 diagnostic JSON export (Issue #4 workaround sample). |

**Category A Subtotal:** ~26 MiB logical (workspace reduced from `16 GiB` to `26 MiB` logical).

---

## 3. Category B — Cleanup Execution Record

| Path (anonymized) | Logical `du` | Btrfs `Total` / `Set shared` | Status | Notes |
| --- | --- | --- | --- | --- |
| `$HOME/ai/codex/TempMon English version 2.1.1/BUILD` | 15 GiB | 14.67 GiB / 5.94 GiB | **Deleted (2027-01-01)** | Unique QA logs, harnesses, diffs, and manifests archived first into `QA_EVIDENCE_2.0.1_2.1.0.tar.zst`. |
| `$HOME/ai/codex/TempMon English version 2.1.1/RELEASE` | 220 MiB | 219.95 MiB / 219.94 MiB | **Deleted (2027-01-01)** | Published `2.0.1` & `2.1.0-3330f07` assets remain on GitHub Releases; non-binary notes/checksums archived locally. |
| `$HOME/Проекты/realese/{BRT-TempMon-Windows-x64.exe,tempmon_2.0.0_*}` | 35 MiB | — | **Deleted (5 files, 2027-01-01)** | Exact SHA-256 duplicates of GitHub Release `v2.0.0`. Parent folder and `SHA256SUMS.txt` preserved. |
| `$HOME/ai/deepseek/BRT-Portfolio/BRT-TempMon` | 20 MiB | 18.38 MiB / 12.22 MiB | **Deleted (2027-01-01)** | Outdated clean clone at `v2.0.0` (`5382a33`), 53 commits behind `main`. |
| `$HOME/ai/codex/TempMon English version 2.1.1/BRT-TempMon/{share,.superpowers,**/__pycache__}` | 3.8 MiB | — | **Deleted (2027-01-01)** | Reproducible ignored build/runtime leftovers inside canonical repo. |
| `$HOME/Проекты/TempMon` | 30 MiB | 29.41 MiB / 29.37 MiB | **Retained (Deferred)** | Superseded pre-2.0.0 tree held intentionally because `third_party/magpie/src/target` is a mounted empty Btrfs subvolume (`/@tempmon_magpie_target`, `subvolid=946`). |

**Deleted Logical Total:** ~15.3 GiB. **Deferred Category B Total:** 30 MiB.

---

## 4. Category C & Shared/External Caches (Do Not Touch)

| Path (anonymized) | Size | Classification | Why Excluded |
| --- | --- | --- | --- |
| `/usr/bin/tempmon`, `/usr/lib/tempmon/`, `/usr/share/tempmon/hw.db`, `/usr/share/applications/tempmon.desktop`, `/usr/share/doc/tempmon/` | System pkg | **Category C** | Installed `tempmon 2.1.0-1` desktop package (actively running). |
| `$HOME/.config/tempmon/config.json`, `$HOME/.config/autostart/tempmon.desktop*` | 4 KiB | **Category C** | Live user settings and KDE Plasma autostart integration. |
| `$HOME/.cargo` | 1.3 GiB | **Shared cache** | Shared Cargo registry across multiple active Rust projects (`CARGO_TARGET_DIR` is not globally set). |
| `$HOME/.local/share/while-packages/git/tempmon.git` | 5.0 MiB | **External project** | Shallow mirror managed by `while-packages` / `packages.while.monster`. |
| Podman images (`debian:trixie`, `debian:sid`, `localhost/brt-trixie-*`) | Shared | **Shared / Other projects** | No TempMon-specific Podman images exist; base/other images serve unrelated projects. |
| `$HOME/.grok/...`, `$HOME/.dsh/...`, `$HOME/.codex/memories_v2/...` | ~1.5 MiB | **Agent state** | Active agent history/metadata; must not be modified. |

---

## 5. Btrfs Physical Space Result & Deferred Subvolume Record

1. **Observed `df` Delta (2027-01-01):**
   - Immediately before deletion: `/home` (`btrfs`, 462 GiB) reported `186 GiB` used (`199,200,030,720 B`), `275 GiB` available (`294,618,218,496 B`).
   - Immediately after deletion: `/home` reported `187 GiB` used (`199,774,228,480 B`), `274 GiB` available (`294,109,917,184 B`).
   - **Immediate `df` reclamation was ~0 B**, exactly as predicted by `btrfs filesystem du` (`Exclusive = 0.00B`), because Snapper snapshots under `/home/.snapshots` (`/@home_snapshots`) currently hold references to the deleted extents.
2. **Expected Physical Reclamation After Snapshot Aging:**
   - Within `BUILD/`, intra-set CoW reflinks had already deduplicated `14.67 GiB` logical down to `5.94 GiB` unique uncompressed extents (`Set shared`).
   - With `compress=zstd:3`, actual physical reclamation after referencing Snapper snapshots age out is estimated at **~2.0–4.5 GiB** (bounded above by ~6.2 GiB).
3. **Deferred Mounted Subvolume (`@tempmon_magpie_target` — Untouched):**
   - **Mountpoint:** `$HOME/Проекты/TempMon/third_party/magpie/src/target`
   - **Subvolume:** `/@tempmon_magpie_target` (`subvolid=946`)
   - **Mount options:** `rw,relatime,compress=zstd:3,ssd,discard=async,space_cache=v2`
   - **`/etc/fstab` template (line 24):** `UUID=<btrfs-root-uuid> $HOME/Проекты/TempMon/third_party/magpie/src/target btrfs subvol=@tempmon_magpie_target,defaults,compress=zstd:3,ssd,discard=async,space_cache=v2 0 0`
   - **Size:** `0 B` (empty directory).
   - **Purpose:** Dedicated Btrfs subvolume originally created to keep the pre-2.0.0 prototype's Rust `target/` out of `/@home` snapshots. Left mounted and unmodified for future unified Btrfs reorganization.
