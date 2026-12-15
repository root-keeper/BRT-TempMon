#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/.." && pwd)"
MAGPIE_DIR="$ROOT_DIR/third_party/magpie"
SRC_DIR="$MAGPIE_DIR/src"
BIN_DIR="$ROOT_DIR/bin"
SHARE_DIR="$ROOT_DIR/share"

mkdir -p "$BIN_DIR" "$SHARE_DIR"

if [[ ! -d "$SRC_DIR" ]]; then
    echo "Error: Magpie source not found at $SRC_DIR" >&2
    exit 1
fi

for tool in cargo git python3; do
    if ! command -v "$tool" >/dev/null 2>&1; then
        echo "Error: required build tool '$tool' not found" >&2
        exit 1
    fi
done

# Apply local minimal patches idempotently
for p in "$MAGPIE_DIR"/patches/*.patch; do
    [[ -e "$p" ]] || continue
    if git -C "$SRC_DIR" apply --reverse --check "$p" >/dev/null 2>&1; then
        echo "[build_magpie] Patch already applied: $(basename "$p")"
    else
        echo "[build_magpie] Applying patch: $(basename "$p")"
        git -C "$SRC_DIR" apply "$p"
    fi
done

echo "[build_magpie] Building Magpie release binary..."
CARGO_ARGS=(build --release --locked --manifest-path "$SRC_DIR/Cargo.toml")
if [[ "${MAGPIE_OFFLINE:-0}" == "1" ]]; then
    CARGO_ARGS+=(--offline)
fi

cargo "${CARGO_ARGS[@]}"

BUILT_BIN="$SRC_DIR/target/release/magpie"
if [[ ! -x "$BUILT_BIN" ]]; then
    echo "Error: built binary missing at $BUILT_BIN" >&2
    exit 1
fi

cp -f "$BUILT_BIN" "$BIN_DIR/tempmon-magpie"
chmod 755 "$BIN_DIR/tempmon-magpie"
strip "$BIN_DIR/tempmon-magpie" 2>/dev/null || true

# Build hw.db for PCI/USB device name resolution from the pinned .hwdb inputs
HWDB_DIR="$SRC_DIR/platform-linux/hwdb"
if [[ ! -f "$HWDB_DIR/generate_hwdb.py" ]]; then
    echo "Error: hwdb generator not found at $HWDB_DIR/generate_hwdb.py" >&2
    exit 1
fi

echo "[build_magpie] Generating hw.db..."
(cd "$HWDB_DIR" && python3 ./generate_hwdb.py -o "$SHARE_DIR" 20-pci-vendor-model.hwdb 20-usb-vendor-model.hwdb)
if [[ ! -s "$SHARE_DIR/hw.db" ]]; then
    echo "Error: hw.db was not generated in $SHARE_DIR" >&2
    exit 1
fi

echo "[build_magpie] Verifying binary..."
"$BIN_DIR/tempmon-magpie" --test
"$BIN_DIR/tempmon-magpie" --version
ls -lh "$BIN_DIR/tempmon-magpie"
ls -lh "$SHARE_DIR/hw.db"
