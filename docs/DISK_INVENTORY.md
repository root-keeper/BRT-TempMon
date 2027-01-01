# Disk Inventory and Cleanup Plan

**Audit Date:** 2027-01-01
**Filesystem:** Btrfs (`compress=zstd:3`, SSD) on root/home partition
**Status:** Inventory only — **no files, worktrees, caches, or snapshots were deleted during this consolidation pass.**

---

## 1. Classification Rules

- **Category A (Unique Data):** Source code, Git history, local private engineering audits/benchmarks, v3 study, historical pre-Magpie archive, and diagnostic samples. **Must preserve.**
- **Category B (Reproducible / Superseded Data):** Rust/Podman compilation trees (`target/`, staging roots), intermediate release candidates, duplicated `.deb`/`.tar.xz` binaries already hosted on GitHub Releases, and outdated duplicate repo copies with zero unique commits. **Candidates for future authorized cleanup.**
- **Category C (Active Installed App & User Data):** Installed Debian package `tempmon 2.1.0-1`, running processes, desktop/autostart entries, and user preferences. **Never modify or remove during repository cleanup.**

---

## 2. Category A — Unique Data (Keep)

| Path (anonymized) | Logical `du` | Subvolume | Contents & Reason to Keep |
| --- | --- | --- | --- |
| `$HOME/ai/codex/TempMon English version 2.1.1/BRT-TempMon` | 28 MiB | `/@home` | Canonical SHA-256 Git repository (contains ~3.5 MiB ignored `share/` + `__pycache__/`). |
| `$HOME/ai/codex/TempMon English version 2.1.1/HANDOFF` | 504 KiB | `/@home` | 29 private engineering, security, license, and storage-subsystem reports. |
| `$HOME/ai/codex/TempMon English version 2.1.1/BENCHMARK_2.1.0` | 1.1 MiB | `/@home` | Benchmark harness, `runs.csv`, JSON probes, hardware comparison logs. |
| `$HOME/ai/codex/TempMon English version 2.1.1/v3.md` | 20 KiB | `/@home` | Read-only v3 architectural improvement study (`2026-12-30`). |
| `$HOME/ai/codex/TempMon English version 2.1.1/ENGINEERING_REVIEW.md` | 49 KiB | `/@home` | Pre-2.0.1 Linux engineering review. |
| `$HOME/ai/codex/TempMon English version 2.1.1/IMPLEMENTATION_REPORT.md` | 18 KiB | `/@home` | 2.0.1 implementation report. |
| `$HOME/ai/codex/TempMon English version 2.1.1/.codex-attachments` | 88 KiB | `/@home` | External Debian packaging audit (`BRT-TempMon_Debian_Audit_2026-12-26.md`). |
| `$HOME/ai/archive/TempMon_legacy` | 40 KiB | `/@home` | Historical pre-Magpie single-file Fedora PySide6 prototype. |
| `$HOME/ai/tempmon-20261226-142227Z.json` | 8 KiB | `/@home` | Live 2.1.0 diagnostic JSON export (Issue #4 workaround sample). |

**Category A Subtotal:** ~30 MiB logical.

---

## 3. Category B — Cleanup Candidates (Awaiting Separate Authorization)

| Path (anonymized) | Logical `du` | Btrfs `Total` / `Set shared` | Btrfs `Exclusive` | Notes |
| --- | --- | --- | --- | --- |
| `$HOME/ai/codex/TempMon English version 2.1.1/BUILD/remediation` | 12 GiB | 11.74 GiB / 4.66 GiB | 0 B | 4 large Rust/Podman trees (`release` 3.5G, `13` 3.4G, `accepted` 2.4G, `14` 2.3G), staged sources, extracted `.deb`s, and small QA logs (~400 KiB already summarized in `HANDOFF/`). |
| `$HOME/ai/codex/TempMon English version 2.1.1/BUILD/d13` | 1.1 GiB | 1.02 GiB / 569.78 MiB | 0 B | Debian 13 Magpie Rust build tree. |
| `$HOME/ai/codex/TempMon English version 2.1.1/BUILD/d14` | 1.1 GiB | 1.02 GiB / 562.59 MiB | 0 B | Debian 14 Magpie Rust build tree. |
| `$HOME/ai/codex/TempMon English version 2.1.1/BUILD/final210` | 917 MiB | 843.82 MiB / 379.72 MiB | 0 B | Offline Cargo cache (`439 MiB`) + source/package verification trees. |
| `$HOME/ai/codex/TempMon English version 2.1.1/BUILD/{check-docs.*,old,source test,w.*,nvtop-*,nv.tar.gz,screens,rc,brt,write210,*.log,*.py}` | ~80 MiB | Included in `BUILD` total | 0 B | Temporary test trees, duplicate `BRT-Build` (`cbf4efd`), v2.0.0 `.deb`s, and test scripts. |
| `$HOME/ai/codex/TempMon English version 2.1.1/RELEASE` | 220 MiB | 219.95 MiB / 219.94 MiB | 0 B | Intermediate RCs (`2.1.0`, `2.1.0-b13e671`, `2.1.0-ac7bb03`, `2.1.0-7800658`, empty `2.1.0-63dd6eb`) + published `2.0.1` & `2.1.0-3330f07` (mirrored on GitHub Releases). |
| `$HOME/Проекты/realese/{BRT-TempMon-Windows-x64.exe,tempmon_2.0.0_*}` | 35 MiB | — | — | Exact SHA-256 duplicates of GitHub Release `v2.0.0` (remove only these 5 files; keep folder for other projects). |
| `$HOME/Проекты/TempMon` | 30 MiB | 29.41 MiB / 29.37 MiB | 0 B | Superseded pre-2.0.0 tree. **Caution:** `third_party/magpie/src/target` is a separate mounted Btrfs subvolume (`/@tempmon_magpie_target`, currently empty); handle mountpoint before removing parent directory. |
| `$HOME/ai/deepseek/BRT-Portfolio/BRT-TempMon` | 20 MiB | 18.38 MiB / 12.22 MiB | 0 B | Outdated clean clone at `v2.0.0` (`5382a33`), 53 commits behind `main`. |
| `$HOME/ai/codex/TempMon English version 2.1.1/BRT-TempMon/{share,__pycache__,.superpowers}` | ~3.5 MiB | — | — | Ignored build/runtime leftovers inside canonical repo. |

**Category B Logical Subtotal:** ~15.4 GiB (`BUILD` 15.1 GiB + `RELEASE` 220 MiB + legacy/duplicates ~88 MiB).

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

## 5. Btrfs Physical Space Caveats

Logical `du` (~15.4 GiB) **does not** equal guaranteed `df` recovery on this Btrfs volume:

1. **Intra-tree Reflinks / Deduplication (`btrfs filesystem du`):** Within `BUILD/` alone, `Total` is `14.67 GiB` while `Set shared` is `5.94 GiB`, meaning over half the logical size is already shared via CoW reflinks among the remediation/build trees.
2. **Snapper Snapshots (`Exclusive = 0.00B`):** Every measured TempMon directory on `/@home` currently reports `0.00B` exclusive extents because existing snapshots under `/home/.snapshots` (`/@home_snapshots`) reference those extents. Deleting Category B files will reclaim **~0 B immediately in `df`** until those snapshots age out under normal Snapper retention.
3. **Zstd Compression (`compress=zstd:3`):** Rust build artifacts, text logs, and staged sources compress heavily on disk. Once Snapper snapshots referencing these extents expire, realistic physical space reclaimed on `/dev/nvme0n1p2` is estimated at **~2.0–4.5 GiB** (strictly bounded above by ~6.2 GiB uncompressed unique extents across `BUILD` + `RELEASE` + legacy copies).
4. **Mounted Empty Subvolume:** `$HOME/Проекты/TempMon/third_party/magpie/src/target` is mounted as `/@tempmon_magpie_target` (0 bytes used). Do not run `rm -rf` across a mountpoint without coordinating fstab/subvolume handling separately.
