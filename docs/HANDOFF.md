# Development Handoff

**Date:** 2027-01-01
**Current Shipped Release:** Linux `2.1.0` (`v2.1.0` / `d7c0268`, Debian 13 & 14 `amd64`) · Windows `2.0.0` (experimental)
**Canonical Repository:** <https://github.com/root-keeper/BRT-TempMon> (branch `main`, SHA-256 Git object format)
**Development Status:** Paused (consolidation, QA archiving, and authorized Category B cleanup complete; PR #6 open for merge; legacy Btrfs subvolume deferred).

---

## 1. Current State

- **Codebase & Packaging:** Clean `main` branch (`5bf2a46`, published `v2.1.0` + PR #3 screenshots) with consolidation documentation in open [PR #6](https://github.com/root-keeper/BRT-TempMon/pull/6) (`docs/consolidation-2027-01-01`).
- **Workspace Footprint:** Reduced from `16 GiB` to `26 MiB` logical after archiving 395 unique QA/release files into local `QA_EVIDENCE_2.0.1_2.1.0.tar.zst` (429.2 KiB, outside Git) and removing `BUILD/`, `RELEASE/`, `BRT-Portfolio/BRT-TempMon`, 5 `v2.0.0` release duplicates, and ignored temp leftovers inside `BRT-TempMon/`.
- **Installed Desktop Instance:** `tempmon 2.1.0-1` (`amd64`) is actively installed and running on the desktop from `/usr/lib/tempmon` with user configuration at `$HOME/.config/tempmon/config.json`.
- **Unit Tests:** 89/89 offline Python/Qt6 tests passed during the consolidation audit (`QT_QPA_PLATFORM=offscreen python3 -m unittest discover -s tests`).
- **Historical Branches:** `feat/i18n-en-2.0.1`, `dev/2.1.0`, and `docs/linux-210-screenshots` are all merged into `main` and preserved on GitHub.

---

## 2. Architectural Invariants (Must Preserve)

Future work must preserve these core design guarantees:
1. **Unprivileged execution:** Runs as a regular desktop user without root helpers, setuid binaries, or sysctl/Polkit changes.
2. **Local-only telemetry:** Private Magpie child process over per-instance `$XDG_RUNTIME_DIR/tempmon-magpie-<pid>-<rand>.ipc` socket; coexists safely with Flatpak Mission Center.
3. **Passive storage profile:** Never trigger `UDisks2.SmartUpdate`, SMART self-tests, `smartctl`, disk `hwmon` polling, or filesystem scans in the background; preserve HDD standby behavior.
4. **Honest unavailable sensors:** Missing or invalid readings render as `N/A` (EN) / `н/д` (RU) and never fabricate zeros.
5. **Bilingual UI & settings compatibility:** Preserve English and Russian translations and maintain backward compatibility with `$HOME/.config/tempmon/config.json`.
6. **Hardware coverage:** Maintain CPU (`coretemp`/RAPL), GPU (Magpie baseline + Intel Arc `xe` extras), RAM/ZRAM, and SATA/NVMe storage + on-demand SMART support.

---

## 3. Open Issues & Known Limitations

### Open GitHub Issues (Not Fixed in Consolidation Pass)
1. **Issue [#5](https://github.com/root-keeper/BRT-TempMon/issues/5) — Intermittent loss of NVMe temperature and SMART data after reboot** *(OPEN, filed 2026-12-30)*:
   - **Observed symptoms:** After some system reboots, NVMe temperature shows `н/д` (`N/A`), the SMART button may disappear from the drive card, or the SMART dialog reports SMART as unavailable, while the drive itself and its block I/O statistics remain visible.
   - **Recorded diagnostic context:** Reported on Debian Forky (`amd64`), KDE Plasma, Samsung SSD 970 EVO Plus 500GB (`/dev/nvme0n1`), `smartmontools 7.5`. Manual `sudo smartctl -x /dev/nvme0` prior to the latest reboot returned valid health (`PASSED`) and temperature.
   - **Related architectural context (from prior internal notes):** Magpie does not automatically reconnect to a late-starting `udisks2` service, UDisks2 property reads are non-atomic, and temporary UDisks2 retrieval failures should be distinguished from genuinely unsupported SMART hardware.
   - **Status:** Tracking issue only; root cause, exact reproduction steps, and post-occurrence `smartctl`/UDisks2 diagnostics remain to be captured in a future bugfix session. No local draft patches exist.

2. **Issue [#4](https://github.com/root-keeper/BRT-TempMon/issues/4) — JSON export fails when saving to a Cyrillic directory** *(OPEN, `bug`, filed 2026-12-26)*:
   - **Observed symptoms:** Diagnostic JSON export from the tray fails with a permissions/space/symlink error when targeting a Cyrillic directory name (e.g., `Документы`), whereas exporting to a Latin-only directory succeeds.
   - **Investigation hint:** Note that on the owner's desktop, `Документы` is a symbolic link to a secondary drive (`$HOME/Документы -> /mnt/.../Документы`); check whether TempMon's safe-export symlink check, Unicode path handling, or both cause the rejection.

### Minor Documentation Drift Noted During Audit
- `README.md` ("Rebuilding generated files") currently states that `0001-minimal-warmup-flag.patch` is the only local Magpie patch, whereas `third_party/magpie/VERSION.json` applies five patches (`0001` through `0005`). Align this in the next documentation or bugfix PR.

---

## 4. Future Roadmap & Resumption Point

### Immediate Next Operations (Separate Tasks)
1. **Merge [PR #6](https://github.com/root-keeper/BRT-TempMon/pull/6):** Review and merge `docs/consolidation-2027-01-01` into `main`.
2. **Deferred Btrfs subvolume cleanup (during general Btrfs reorganization):** Unmount and remove empty `/@tempmon_magpie_target` (`subvolid=946`), remove its `/etc/fstab` line (line 24), and delete the superseded `$HOME/Проекты/TempMon` directory (`30 MiB`). See [DISK_INVENTORY.md](DISK_INVENTORY.md).
3. **Bugfix release (`2.1.1` candidate):**
   - Investigate and fix Issue #5 (post-reboot NVMe temp/SMART loss and UDisks2 reconnection / transient-error handling).
   - Investigate and fix Issue #4 (JSON export to Cyrillic and/or symlinked directories).
   - Sync `README.md` patch-list note with `third_party/magpie/VERSION.json`.

### Longer-Term `v3.x` Study Directions (Distilled from Local `v3.md`)
- Improve hardware/backend resilience (automatic UDisks2 reconnect, clear distinction between unsupported vs transiently unavailable SMART).
- Carefully extend storage observability (cached SMART summary on drive cards, export schema v2 with `rates_valid` / stale I/O / generation verification without adding serials/WWNs, detector/statistics gap alignment).
- Keep the existing Python/Qt6 + Magpie architecture rather than rewriting the GUI or introducing privileged daemons unless a separate architectural decision is made.

### Quick Verification Commands When Resuming Development
```bash
git status -sb
git branch -a -vv
python3 -m py_compile tempmon_linux.py $(find tempmon -name '*.py')
QT_QPA_PLATFORM=offscreen python3 -m unittest discover -s tests -v
```
