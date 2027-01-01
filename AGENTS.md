# Agent Instructions — BRT™ TempMon

This file defines repository-specific rules and operational context for AI coding agents working in `BRT-TempMon`.

## Repository Facts

- **Public repository:** <https://github.com/root-keeper/BRT-TempMon>
- **Default branch:** `main`
- **Git object format:** **SHA-256** (`extensions.objectformat=sha256`). Do not mix SHA-1 bundles or remotes.
- **Primary product:** Linux Qt6 + Python 3 hardware/temperature monitor backed by a private Magpie (`gng`) Rust daemon over NNG + Protobuf IPC. Experimental Windows implementation lives in `tray_monitor.pyw` and `windows-portable/`.
- **License:** `GPL-3.0-or-later`. Preserve all third-party notices and `third_party/magpie/VERSION.json` provenance.

## Non-Negotiable Product Invariants

1. **Unprivileged & local:** Never add root helpers, setuid binaries, Polkit rules, sysctl edits, or outbound network telemetry.
2. **Passive storage profile:** Never call `UDisks2.SmartUpdate`, SMART self-tests, `smartctl`, background disk `hwmon` polling, or filesystem scans. Preserve HDD standby behavior.
3. **Private IPC isolation:** Keep per-instance `$XDG_RUNTIME_DIR/tempmon-magpie-<pid>-<rand>.ipc` sockets so TempMon never interferes with Flatpak Mission Center.
4. **Honest unavailable sensors:** Display missing/invalid metrics as `N/A` (EN) or `н/д` (RU); never substitute fabricated zeros.
5. **Bilingual & config compatibility:** Preserve English and Russian UI strings (`tempmon/i18n.py`) and keep `$HOME/.config/tempmon/config.json` backward-compatible.
6. **Public hygiene:** Never commit personal home paths, credentials, host telemetry dumps, disk serial numbers/WWNs, large build directories (`target/`, `dist/`, `build/`), or private local handoff notes (`HANDOFF/`, `BENCHMARK_2.1.0/`).

## Language & Git Hygiene

- Write all documentation, code comments, commit messages, PR descriptions, and issue notes in clear, concise **English**.
- Never force-push or rewrite published history on `main`.
- Keep changes scoped to the assigned task; verify local vs `origin` refs after pushing.

## Key Documentation

- [README.md](README.md) — user overview, installation, and rebuild workflow
- [ARCHITECTURE.md](ARCHITECTURE.md) — Magpie IPC and collector architecture
- [docs/HANDOFF.md](docs/HANDOFF.md) — current release state, open issues (#4, #5), and resumption guide
- [docs/SOURCE_PROVENANCE.md](docs/SOURCE_PROVENANCE.md) — upstream pinned revisions and local Magpie patches (`0001`–`0005`)
- [docs/CONSOLIDATION_REPORT.md](docs/CONSOLIDATION_REPORT.md) — workspace consolidation record
- [docs/DISK_INVENTORY.md](docs/DISK_INVENTORY.md) — local disk/cache inventory and Btrfs accounting notes
- [docs/VALIDATION.md](docs/VALIDATION.md) — latest verification record

## Fast Verification

```bash
python3 -m py_compile tempmon_linux.py $(find tempmon -name '*.py')
QT_QPA_PLATFORM=offscreen python3 -m unittest discover -s tests -q
```
