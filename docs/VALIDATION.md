# Consolidation Validation

**Date:** 2027-01-01
**Repository:** `BRT-TempMon` (`main` base `5bf2a46`, SHA-256 object format)

---

## 1. Checks Performed

| Check | Command / Method | Result |
| --- | --- | --- |
| **Filesystem & subvolume baseline** | `df -hT`, `findmnt`, `btrfs filesystem du -s` | Recorded baseline disk usage, Btrfs `compress=zstd:3` options, `/@home`, `/@home_cache`, `/@tempmon_magpie_target` mounts, and `Exclusive = 0.00B` snapshot pinning. |
| **Repository integrity** | `git fsck --no-dangling` in canonical `BRT-TempMon` | **PASS** — 333 objects verified, 0 corrupt/missing objects. One unreachable loose blob (`57836349...`) inspected and confirmed to be an obsolete draft of `0002-tempmon-storage.patch`. |
| **Remote & tag parity** | `git ls-remote origin`, `git fetch --tags origin`, `git branch -a -vv`, `gh api` | **PASS** — All 4 branches (`main`, `dev/2.1.0`, `docs/linux-210-screenshots`, `feat/i18n-en-2.0.1`) and 3 tags (`v2.0.0`, `v2.0.1`, `v2.1.0`) match `origin` prior to docs commit. |
| **Legacy copy diff audit** | Python tree diff of `$HOME/Проекты/TempMon` vs `v2.0.0` & `main`; `git status`/`log` on `BRT-Portfolio/BRT-TempMon` | **PASS** — Zero unmerged commits or unique modern source fixes found outside the canonical repo. |
| **Release asset SHA-256 audit** | `sha256sum` vs GitHub Release API digests for `v2.0.0`, `v2.0.1`, `v2.1.0` | **PASS** — All published `.deb`, `.tar.xz`, `.exe`, release notes, and buildinfo files match GitHub byte-for-byte. |
| **Installed package parity** | `diff -rq /usr/lib/tempmon/tempmon ./tempmon`, `dpkg-deb` payload SHA-256 vs `/usr/lib/tempmon/tempmon-magpie`, `/proc/<pid>/fd` check | **PASS** — Installed `tempmon 2.1.0-1` Python modules match `main` 100%, installed `tempmon-magpie` matches Debian 14 `v2.1.0` `.deb` (`736d5f1a...`), and running processes have no open file descriptors inside `BUILD/` or legacy trees. |
| **Python syntax check** | `python3 -m py_compile tempmon_linux.py tempmon/**/*.py` | **PASS** — Zero syntax errors. |
| **Offline unit test suite** | `QT_QPA_PLATFORM=offscreen python3 -m unittest discover -s tests -q` | **PASS** — 89 tests ran in `7.57s`, `OK`. |
| **Public repository hygiene** | Grep scan for local usernames/home paths, tokens, keys, serials, UUIDs, and large binaries across staged changes | **PASS** — No private paths, credentials, UUIDs, host telemetry dumps, or build artifacts included in committed documentation. |
| **Post-cleanup integrity** | `tar --zstd -tf` + `sha256sum` on `QA_EVIDENCE_2.0.1_2.1.0.tar.zst`; `git fsck --no-dangling`; `git status --ignored -s`; `df -B1`; `findmnt`; active `tempmon` PID check | **PASS** — 395 archived QA files verified (`429.2 KiB`), canonical repo clean (`333/333` objects, zero ignored leftovers), `@tempmon_magpie_target` (`subvolid=946`) untouched, running desktop processes untouched. |

---

## 2. Explicit Scope Limitations (Not Run by Design)

Per consolidation safety constraints, the following were intentionally **not** executed:
- No Rust/Magpie recompilation, Cargo builds, or Podman Debian packaging runs.
- No hardware stress tests, SMART self-tests, or suspend/reboot reproduction of Issue #5.
- No live diagnostic JSON export test into Cyrillic paths (Issue #4).
- No modification to installed packages, systemd/Polkit/APT/dpkg/Snapper/Btrfs configurations, `/etc/fstab`, or active TempMon processes.
- No re-execution of unit tests, builds, or QA after the cleanup pass (only documentation and local filesystem cleanup were performed).
- `$HOME/Проекты/TempMon` and its mounted empty subvolume `/@tempmon_magpie_target` were intentionally left untouched.
