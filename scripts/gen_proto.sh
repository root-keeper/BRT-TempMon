#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/.." && pwd)"
PROTO_SRC="$ROOT_DIR/third_party/magpie/src/types/src"
PROTO_OUT="$ROOT_DIR/tempmon/proto"

if ! command -v protoc >/dev/null 2>&1; then
    echo "Error: protoc not found (install protobuf-compiler)" >&2
    exit 1
fi

mkdir -p "$PROTO_OUT"
rm -f "$PROTO_OUT"/*_pb2.py

protoc \
    -I "$PROTO_SRC" \
    --python_out="$PROTO_OUT" \
    "$PROTO_SRC"/*.proto

# protoc generates flat `import xxx_pb2 as ...` inside package directories;
# convert intra-package imports to relative imports so `tempmon.proto.*` works anywhere.
python3 - "$PROTO_OUT" <<'PY'
import pathlib, re, sys

out_dir = pathlib.Path(sys.argv[1])
pb_names = {p.stem for p in out_dir.glob("*_pb2.py")}

for pb in sorted(out_dir.glob("*_pb2.py")):
    text = pb.read_text(encoding="utf-8")
    for mod in pb_names:
        text = re.sub(
            rf"^import {re.escape(mod)} as ",
            f"from . import {mod} as ",
            text,
            flags=re.MULTILINE,
        )
    pb.write_text(text, encoding="utf-8")

init_py = out_dir / "__init__.py"
init_py.write_text(
    '"""Generated Protobuf bindings from Magpie original .proto schemas (GPL-3.0-or-later)."""\n',
    encoding="utf-8",
)
print(f"Generated {len(pb_names)} proto modules in {out_dir}")
PY
