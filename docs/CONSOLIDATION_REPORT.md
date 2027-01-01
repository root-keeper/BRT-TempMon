# Consolidation Report

**Date:** 2027-01-01
**Repository:** <https://github.com/root-keeper/BRT-TempMon>
**Canonical Branch:** `main` (`5bf2a46d2056e1cf95f268c916f994928cb1bbe9450977e5a04349b216533250` prior to documentation commit)
**Git Object Format:** SHA-256
**Scope:** Workspace inventory, Git history reconciliation, and authorized post-audit cleanup of reproducible Category B artifacts (no feature work, no bug fixes, no Btrfs/fstab/system modifications).

---

## 1. Executive Summary

A full local filesystem audit located all copies, historical prototypes, release archives, build trees, and agent workspace traces of BRT™ TempMon, followed by an authorized cleanup pass.

Key outcomes:
- **Canonical working repository confirmed:** `$HOME/ai/codex/TempMon English version 2.1.1/BRT-TempMon`. It is the only complete, up-to-date Git checkout (`main` matches `origin/main` at 57 commits) and its Python package matches the installed `tempmon 2.1.0-1` desktop package byte-for-byte.
- **No lost code or unmerged branches:** All four historical branches (`main`, `dev/2.1.0`, `docs/linux-210-screenshots`, `feat/i18n-en-2.0.1`) match GitHub and are ancestors of `main`. Consolidation docs are published via branch `docs/consolidation-2027-01-01` ([PR #6](https://github.com/root-keeper/BRT-TempMon/pull/6)).
- **Tag synchronization:** Local tags were synced with GitHub (`git fetch --tags origin`), bringing in `v2.1.0` (`d7c0268`).
- **Installed desktop monitor untouched:** The active `tempmon 2.1.0-1` installation under `/usr/lib/tempmon`, its running daemon, and `$HOME/.config/tempmon/` were preserved intact.
- **Authorized cleanup executed:** Before deletion, 395 unique QA logs, acceptance scripts, manifests, diffs, and release notes from `BUILD/` and `RELEASE/` were preserved locally outside Git in `QA_EVIDENCE_2.0.1_2.1.0.tar.zst` (429.2 KiB, verified). Approximately **15.3 GiB** of logical reproducible artifacts (`BUILD/`, `RELEASE/`, outdated `BRT-Portfolio/BRT-TempMon`, 5 verified `v2.0.0` release duplicates, and ignored temp files in `BRT-TempMon/`) were then removed, shrinking the workspace from `16 GiB` to `26 MiB` logical.
- **Deferred subvolume tree:** `$HOME/Проекты/TempMon` (`30 MiB`) was intentionally left untouched because `third_party/magpie/src/target` hosts a separately mounted empty Btrfs subvolume (`/@tempmon_magpie_target`, `subvolid=946`) to be handled during a future unified Btrfs reorganization.

---

## 2. Discovered Local Copies and Traces

All paths below are anonymized with `$HOME` for public repository hygiene.

| Location | Type | Logical `du` | Btrfs Subvolume | Git / Version State | Disposition |
| --- | --- | --- | --- | --- | --- |
| `$HOME/ai/codex/TempMon English version 2.1.1/BRT-TempMon` | Full Git repo (SHA-256) | 28 MiB | `/@home` | `main` `5bf2a46` == `origin/main`; clean working tree | **Keep (Canonical)** |
| `$HOME/ai/codex/TempMon English version 2.1.1/{HANDOFF,BENCHMARK_2.1.0,v3.md,ENGINEERING_REVIEW.md,IMPLEMENTATION_REPORT.md,.codex-attachments}` | Local private engineering docs, reviews, benchmarks, v3 study | ~1.7 MiB | `/@home` | Outside Git (intentionally private) | **Keep locally (Category A)** |
| `$HOME/ai/codex/TempMon English version 2.1.1/BUILD` | Rust/Podman build trees, offline Cargo stage, QA logs | ~15 GiB | `/@home` | Unique QA logs/scripts archived to `QA_EVIDENCE_2.0.1_2.1.0.tar.zst` | **Deleted (Category B)** |
| `$HOME/ai/codex/TempMon English version 2.1.1/RELEASE` | Packaged `.deb` and `.tar.xz` builds (`2.0.1`, `2.1.0*`) | 220 MiB | `/@home` | `2.0.1` & `2.1.0-3330f07` verified byte-identical to GitHub Releases; non-binary notes archived | **Deleted (Category B)** |
| `$HOME/ai/deepseek/BRT-Portfolio/BRT-TempMon` | Outdated Git clone (SHA-256) | 20 MiB | `/@home` | `main` `5382a33` (`v2.0.0`), 53 commits behind, clean, 0 unique commits | **Deleted (Category B)** |
| `$HOME/Проекты/TempMon` | Non-Git pre-2.0.0 tree + nested Magpie `.git` | 30 MiB | `/@home` + empty `/@tempmon_magpie_target` (`subvolid=946`) | Pre-2.0.0 prototype (2026-11-28); superseded by `v2.0.0`–`v2.1.0` | **Retained for Btrfs reorganization** |
| `$HOME/ai/archive/TempMon_legacy` | Historical pre-Magpie Fedora single-file prototype | 40 KiB | `/@home` | Standalone PySide6 `tempmon_linux.py` (archived 2026-12-21) | **Keep locally (Category A)** |
| `$HOME/Проекты/realese/{BRT-TempMon-Windows-x64.exe,tempmon_2.0.0_*}` | 5 published `v2.0.0` release files (in shared folder) | ~35 MiB | `/@home` | SHA-256 matches GitHub Release `v2.0.0`; parent folder & `SHA256SUMS.txt` kept | **Deleted (5 files only, Category B)** |
| `$HOME/ai/tempmon-20261226-142227Z.json` | Live diagnostic JSON export (Issue #4 workaround sample) | 8 KiB | `/@home` | Contains host disk telemetry; keep outside Git | **Keep locally (Category A)** |
| `$HOME/.local/share/while-packages/git/tempmon.git` | Shallow bare mirror (`grafted`) | 5.0 MiB | `/@home` | Managed by external `while-packages` catalog | **Do not touch (External tool)** |
| `/usr/lib/tempmon`, `/usr/bin/tempmon`, `$HOME/.config/tempmon/` | Installed Debian package `tempmon 2.1.0-1` & user settings | System / 4 KiB | `/@`, `/@home` | Active desktop monitor (`v2.1.0-3330f07`) | **Do not touch (Category C)** |

No TempMon worktrees were found under `$HOME/.codex/worktrees/` or `$HOME/.codex-secondary/worktrees/`, and no TempMon archives were found on secondary storage mounts.

---

## 3. Git Branch and Tag Matrix

| Ref | Type | Local SHA (short) | Remote SHA (short) | Commits Not in `main` | Status |
| --- | --- | --- | --- | --- | --- |
| `main` | Branch | `5bf2a46` | `5bf2a46` | 0 | Canonical default branch (matches GitHub) |
| `dev/2.1.0` | Branch | `a0ef6ad` | `a0ef6ad` | 0 | Merged via PR #2 (`d7c0268`) |
| `docs/linux-210-screenshots` | Branch | `f9ed77c` | `f9ed77c` | 0 | Merged via PR #3 (`5bf2a46`) |
| `feat/i18n-en-2.0.1` | Branch | `7721484` | `7721484` | 0 | Merged via PR #1 (`cbc7b06`) |
| `v2.0.0` | Tag | `5382a33` | `5382a33` | 0 | Published GitHub Release (`2026-12-15`) |
| `v2.0.1` | Tag | `cbc7b06` | `cbc7b06` | 0 | Published GitHub Release (`2026-12-24`) |
| `v2.1.0` | Tag | `d7c0268` | `d7c0268` | 0 | Synced locally; Published GitHub Release (`2026-12-26`) |

One unreachable loose blob (`57836349...`) was found via `git fsck --unreachable`; inspection confirmed it is an earlier draft of `0002-tempmon-storage.patch` already superseded in `main`.

---

## 4. Legacy Copy Diff Audit

- **`BRT-Portfolio/BRT-TempMon`:** Identical to tag `v2.0.0` (`5382a33`). All 4 commits are ancestors of `main`. No untracked or modified files.
- **`$HOME/Проекты/TempMon`:** Pre-GitHub prototype from 2026-11-28. All functional capabilities (Magpie IPC, Intel `xe` extra collector, disk collectors, Debian packaging, Windows portable) were superseded by `v2.0.0` and `v2.1.0`. The single local diff inside `third_party/magpie/src/src/main.rs` corresponds to the `--minimal-warmup` flag already formalized as `third_party/magpie/patches/0001-minimal-warmup-flag.patch`.
- **`$HOME/ai/archive/TempMon_legacy`:** Pre-Magpie direct-sysfs Fedora prototype (40 KiB). Preserved locally as historical reference.

---

## 5. Consolidation Actions Performed

1. Verified complete parity between the canonical repository, GitHub `origin`, GitHub Releases (`v2.0.0`, `v2.0.1`, `v2.1.0`), and the installed `tempmon 2.1.0-1` package.
2. Synchronized remote tag `v2.1.0` into the canonical repository.
3. Confirmed that private workspace notes (`HANDOFF/`, `BENCHMARK_2.1.0/`, `v3.md`, `ENGINEERING_REVIEW.md`, `IMPLEMENTATION_REPORT.md`, live JSON export) remain safely outside the public Git tree while their architectural and operational takeaways are distilled into `docs/` and `AGENTS.md`.
4. Confirmed that open GitHub Issues [#4](https://github.com/root-keeper/BRT-TempMon/issues/4) and [#5](https://github.com/root-keeper/BRT-TempMon/issues/5) (including the post-reboot NVMe temperature/SMART loss report) are preserved and referenced in [HANDOFF.md](HANDOFF.md).
5. Extracted 395 unique QA logs, acceptance outputs, scripts, diffs, manifests, and release notes from `BUILD/` and `RELEASE/` into a local private archive (`QA_EVIDENCE_2.0.1_2.1.0.tar.zst`, `429.2 KiB`), then executed the authorized removal of `BUILD/`, `RELEASE/`, `BRT-Portfolio/BRT-TempMon`, the 5 `v2.0.0` duplicate release files in `$HOME/Проекты/realese/`, and ignored temp/build leftovers (`share/`, `.superpowers/`, `__pycache__/`) inside the canonical repo.
6. Left `$HOME/Проекты/TempMon` (and its mounted empty subvolume `/@tempmon_magpie_target`, `subvolid=946`), installed binaries, user settings, shared caches, and Btrfs snapshots untouched.
