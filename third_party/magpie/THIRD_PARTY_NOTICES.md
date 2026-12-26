# Third-Party Notices (Magpie)

BRT™ TempMon integrates and distributes components from the following
open-source projects:

## 1. Magpie (Mission Center Data Gatherer / `gng`)
- **Upstream:** https://gitlab.com/mission-center-devs/gng
- **Pinned Commit:** `b5339d326cd4a6787db2859a26ec5a110faa83b6` (v1.2.0)
- **Copyright:** Copyright (c) Mission Center Developers (Jan Luca, jojo2357, Romeo Calota, and contributors)
- **License:** GNU General Public License v3.0 or later (`GPL-3.0-or-later`)
- **Full license text:** See `src/COPYING`
- **Local modifications:** Optional `--minimal-warmup` CLI flag (`third_party/magpie/patches/0001-minimal-warmup-flag.patch`) to skip initial warm-up of unused subsystems (apps, services, network, batteries, processes) when invoked by BRT™ TempMon.
- **TempMon storage profile** ([patch](patches/0002-tempmon-storage.patch), 2026-12-26).
  This cumulative patch also adds validated block I/O samples, generation checks
  and optional proto2 fields for session statistics. Manual SMART diagnostics
  include partial ATA and NVMe results, source validity and indexed sensors.
  The vendored binary enables the Cargo feature `tempmon-storage` by default.
  It uses cached UDisks temperatures and kernel mount metadata, skips filesystem
  usage queries and avoids a disk refresh after manual SMART requests.

## 2. nvtop (GPU Info Extraction Library, bundled via Magpie)
- **Upstream:** https://github.com/Syllo/nvtop
- **Pinned Commit:** `71094a9f7dfbfe7cbe9faebfdf055e580a034283`
- **Copyright:** Copyright (c) Maxime Schmitt and nvtop contributors
- **License:** GNU General Public License v3.0 or later (`GPL-3.0-or-later`)

## 3. Hardware Database (`hwdb`, bundled in Magpie)
- **Files:** `20-pci-vendor-model.hwdb`, `20-usb-vendor-model.hwdb`, `30-linuxhw-wifi.hwdb`
- **License:** The source provides GPLv2 and LGPLv2.1 texts for the PCI/USB databases (see `third_party/magpie/src/platform-linux/hwdb/LICENSE.GPL2` and `LICENSE.LGPL2.1`); `30-linuxhw-wifi.hwdb` is generated from linux-hardware.org probe data and records `CC BY 4.0` attribution and source commits in its header.

## 4. TempMon License Compatibility
BRT™ TempMon's own code is licensed under `GPL-3.0-or-later` (Copyright (c) 2026 ByReT (FqU); see `LICENSE` and `COPYRIGHT` in repository root). Magpie, nvtop and the other third-party components remain under their original licenses and copyrights and are not relicensed. Protobuf definitions in `tempmon/proto/` are generated directly from Magpie's original `.proto` files (`third_party/magpie/src/types/src/*.proto`) with attribution supplied separately in COMPONENTS.txt.

The Linux package includes COMPONENTS.txt with the Cargo index, nested grants, native notices and schema headers. Generated bindings omit some original headers. See scripts/component_notices.py in the project root.
- 2026-12-26 [0003-reply-ownership](patches/0003-reply-ownership.patch) — Retain the NNG reply allocation through every send result.
- 2026-12-26 [0004-telemetry-profile](patches/0004-telemetry-profile.patch) — Limit requests to telemetry and bound NNG operations.
- 2026-12-26 [0005-offline-native](patches/0005-offline-native.patch) — Verify local nvtop content and replay native patches without HTTP.
