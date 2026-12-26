# Linux 2.1.0 source and relinking

Obtain tempmon-2.1.0-source.tar.xz beside the two DEBs. Verify the release
SHA256SUMS before extracting. In the extracted directory check
`sha256sum --strict -c SHA256SUMS.sha256` to detect a damaged manifest,
then `sha256sum --strict -c SHA256SUMS` to check the files.
SOURCE_COMMIT identifies the TempMon revision.
Cargo.lock pins package digests. The registry includes Linux archives and
resolution metadata for other lock targets. The UPower directory preserves
the MPL sources and original manifest alongside its standalone manifest.

Use Debian 13 or 14 amd64 with Rust 1.97.0, Cargo, build-essential,
dpkg-dev, git, patch, cmake, ninja-build, pkg-config, protobuf-compiler,
libdrm-dev, libudev-dev, libgbm-dev, rsync, Python 3, python3-pyqt6,
python3-protobuf and libnng-dev. Start with an empty Cargo home.
The Magpie patches are already applied. The nvtop manifest records patch
order. scripts/gen_proto.sh regenerates bindings from the included schemas.

```sh
export CARGO_HOME="$(mktemp -d)"
export MAGPIE_OFFLINE=1
bash scripts/build_magpie.sh
bash scripts/build_deb.sh
```

To replace the LGPL 2.1 udisks2 Rust library after verifying the pristine
tree, extract inputs/registry/udisks2-0.3.1.crate with tar xf in the root.
Edit the extracted sources and append the following to .cargo/config.toml.

```toml
[patch.crates-io]
udisks2 = { path = "udisks2-0.3.1" }
```

Run `(cd third_party/magpie/src && cargo update --offline -p udisks2)`
to refresh the local lock. Run the following in the modified source root.

```sh
(cd third_party/magpie/src && cargo build --frozen --release)
mkdir -p bin
cp third_party/magpie/src/target/release/magpie bin/tempmon-magpie
```

Use the resulting bin/tempmon-magpie with TEMPMON_MAGPIE_BIN. Keep modified
builds separate from release originals. The library license permits changes
under its terms. No project restriction prevents debugging those changes.

Maintainers stage from a clean revision after fetching the locked Linux
graph with Cargo. Run `python3 scripts/linux_sources.py tempmon-2.1.0-source /path/to/nvtop.tar.gz`
and archive that directory with tar cJf. Preserve all upstream notices.

## Linux archive differences

inputs/Cargo.lock.upstream is the original lock at SOURCE_COMMIT. The Linux
lock and local registry substitute only archive checksums for repacked
libloading, vcpkg, ring, nng-c-sys and ureq. Versions and dependency edges
stay fixed. scripts/linux_sources.py verifies the original checksums, then
omits Windows objects, test fixtures and disabled mbedTLS sources while
retaining their license files. No compiled source file is edited. Public
test constants in upstream code are not deployment credentials. The index
uses upstream identities. Verify actual archive hashes with SHA256SUMS.
