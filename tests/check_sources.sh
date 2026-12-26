#!/bin/bash
set -eu
cd "$1"
for file in docs/storage-example.json SOURCE_COMMIT SHA256SUMS inputs/nvtop.tar.gz inputs/registry/udisks2-0.3.1.crate inputs/git/upower/LICENSE third_party/magpie/src/types/src/disks.proto scripts/gen_proto.sh REBUILD.md; do
    test -s "$file" || { echo "Missing source input $file" >&2; exit 1; }
done
sha256sum --strict --quiet -c SHA256SUMS.sha256
sha256sum --strict --quiet -c SHA256SUMS
test -z "$(find . \( -name '*.dll' -o -name .git -o -name HANDOFF -o -name __pycache__ -o -name target \) -print -quit)"
export CARGO_HOME=$(mktemp -d)
trap 'rm -rf "$CARGO_HOME"' EXIT
cd third_party/magpie/src
cargo tree --frozen -p magpie -e normal,build >/dev/null
python3 - <<'PY'
from pathlib import Path
import tarfile
for path in Path('../../../inputs/registry').glob('*.crate'):
    with tarfile.open(path) as archive:
        for item in archive:
            if item.name.endswith('.gpg.key') and archive.extractfile(item).read().startswith(b'-----BEGIN PGP PUBLIC KEY BLOCK-----'):
                continue
            if item.name.endswith(('.dll', '.lib', '.exe', '.o', '.key', '.key.enc')):
                raise SystemExit(f'Unnecessary release input {item.name}')
PY
