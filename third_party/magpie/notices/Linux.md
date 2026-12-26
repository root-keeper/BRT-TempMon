# Linux distribution components

TempMon is GPL-3.0-or-later. See COPYRIGHT and LICENSE. The index lists
name-version, Cargo reachability, declared terms, selected terms and
Cargo.lock SHA-256 or source. Normal dependencies may be optimized out.
Build tools and macros are listed for source completeness. Their output
may be embedded. Alternative grants are retained for reference. Combined
terms apply together. Nested files keep their own terms.

Magpie includes static NNG C (MIT, nng/LICENSE.txt under the BSL wrapper),
SQLite 3.54.1 (public domain, separate MIT wrapper), LACT run_forked.rs
and app-rummage (MIT), and selected nvtop C files (GPL-3.0-or-later with
MIT AMD utilities, amdgpu_ids.h and DRM notices). See build_nvtop for
the compiled list. The header inventory includes source-only files such
as ini.c. System Python, Qt, Protobuf runtime, libnng for Python, GBM,
libdrm, udev, libc and GCC runtime are installed separately.

The matching tempmon-2.1.0-source.tar.xz beside the packages contains
the editable MPL files including UPower and the statically linked
udisks2 Rust library under LGPL 2.1. See the included library licenses
and Linux build instructions for modification and relinking. Modification
for personal use and reverse engineering for debugging such changes
are permitted. UPower's manifest says MIT but its source and LICENSE
specify MPL 2.0. We preserve those terms without relying on MIT alone.

Magpie schema notices cover generated Python and Rust bindings. hw.db
uses only the systemd PCI and USB imports. See LICENSE.hwdb.GPL2 and
LICENSE.hwdb.LGPL2.1. Wi-Fi data retains separate CC BY 4.0 attribution.

## Supplemental texts missing from published crates

Each path is relative to the repository at the crate's .cargo_vcs_info.json revision.

- gbm-sys https://github.com/Drakulix/gbm.rs/blob/2b4047f8e5ab4d050d4ed88f5ee2515069478fac/LICENSE
- bmart-derive https://github.com/eva-ics/bmart/blob/bb2903dc9c3364cc28064d20baa8ae06bc334127/LICENSE
- bitcode_derive https://github.com/SoftbearStudios/bitcode/blob/f41da053c08178189aaee8c62f4c6e738add6eda/LICENSE-MIT
- fluent-langneg https://github.com/projectfluent/fluent-langneg-rs/blob/7fdc590466ea63ca2367ac10fb1b881fe561f1a8/LICENSE-MIT
- intl_pluralrules https://github.com/zbraniecki/pluralrules/blob/d0715d5b7cca72e228d6e6c4de154bd30dfdd06a/intl_pluralrules/LICENSE-MIT
- drm-fourcc https://github.com/danielzfranklin/drm-fourcc-rs/tree/7b9f80060ffd4b35cd236437e65a17fb517d163c
