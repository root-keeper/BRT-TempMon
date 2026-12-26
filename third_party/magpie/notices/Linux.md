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

The first five links use the revisions in the crates’ .cargo_vcs_info.json files.

- gbm-sys https://github.com/Drakulix/gbm.rs/blob/2b4047f8e5ab4d050d4ed88f5ee2515069478fac/LICENSE
- bmart-derive https://github.com/eva-ics/bmart/blob/bb2903dc9c3364cc28064d20baa8ae06bc334127/LICENSE
- bitcode_derive https://github.com/SoftbearStudios/bitcode/blob/f41da053c08178189aaee8c62f4c6e738add6eda/LICENSE-MIT
- fluent-langneg https://github.com/projectfluent/fluent-langneg-rs/blob/7fdc590466ea63ca2367ac10fb1b881fe561f1a8/LICENSE-MIT
- intl_pluralrules https://github.com/zbraniecki/pluralrules/blob/d0715d5b7cca72e228d6e6c4de154bd30dfdd06a/intl_pluralrules/LICENSE-MIT

drm-fourcc 2.2.0 declares MIT. The release tree has no separate license
file. Upstream later merged the MIT text in PR #21. The supplement
reproduces that LICENSE verbatim after the contributor credits.

- Release tree https://github.com/dzfranklin/drm-fourcc-rs/tree/7b9f80060ffd4b35cd236437e65a17fb517d163c
- Manifest https://github.com/dzfranklin/drm-fourcc-rs/blob/7b9f80060ffd4b35cd236437e65a17fb517d163c/Cargo.toml
- Credits https://github.com/dzfranklin/drm-fourcc-rs/blob/7b9f80060ffd4b35cd236437e65a17fb517d163c/README.md
- Pull request https://github.com/dzfranklin/drm-fourcc-rs/pull/21
- Merged text https://github.com/dzfranklin/drm-fourcc-rs/blob/4ba963279eaa3de887bbaf334237722f650ca059/LICENSE

## Data provenance and generated files

The PCI and USB files match the following systemd imports byte for byte.
The source archive includes these editable tables and generate_hwdb.py.
TempMon converts the two 20-* files into the separate SQLite hw.db.
The generator does not read the Wi-Fi table.

- PCI https://github.com/systemd/systemd/blob/0453506073c2fb9ece6c45f9cde3ddcdf210e5ef/hwdb.d/20-pci-vendor-model.hwdb
- USB https://github.com/systemd/systemd/blob/b8fbcbf2b7486d78d7e0449dfe190131ac5b8b1c/hwdb.d/20-usb-vendor-model.hwdb

The systemd project defaults to LGPL-2.1-or-later where unspecified.
See https://github.com/systemd/systemd/blob/0453506073c2fb9ece6c45f9cde3ddcdf210e5ef/LICENSES/README.md
The imported identifiers have separate terms. We select GPL-2.0-or-later
from GPL-2.0-or-later OR BSD-3-Clause for both ID databases.
PCI ID Project compilation and formatting copyright Martin Mares and
Albert Pool. See the 19 June 2026 terms at
https://github.com/pciutils/pciids/blob/a18f209e399409fd11c5da6898c567766d901663/pci.ids
USB ID Repository copyright Stephen J. Gowdy and contributions by volunteers.
See https://usb-ids.gowdy.us/ for the database and generated file terms.
These references describe the underlying projects. The imported hwdb files
are the pinned inputs, not downloads of today's ID lists.

Rust standard library notices are provided separately in the Rust documentation
installed beside this index. The development tools themselves are separate.
