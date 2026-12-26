#!/bin/bash
# Run only in a disposable extracted source tree.
set -eu
cd "$1"
export MAGPIE_OFFLINE=1
mkdir -p fake
printf '#!/bin/sh\necho "Unexpected build or download" >&2\nexit 99\n' >fake/cargo
chmod +x fake/cargo
export PATH="$PWD/fake:$PATH"
for f in SHA256SUMS inputs/nvtop.tar.gz inputs/registry/udisks2-0.3.1.crate inputs/git/upower/LICENSE third_party/magpie/src/platform-linux/3rdparty/nvtop/patches/nvtop-amdgpu-h.patch; do
    mv "$f" "$f.bak"
    for kind in missing corrupted; do
        if bash scripts/build_magpie.sh >fake/log 2>&1 || ! grep -Fq "$f" fake/log || grep -q 'Unexpected build' fake/log; then
            cat fake/log
            exit 1
        fi
        printf corrupt >"$f"
    done
    mv "$f.bak" "$f"
done
