"""Verify the integrated Magpie patch sequence and obtain the pinned C archive."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
MAGPIE = ROOT / 'third_party/magpie'
version = json.loads((MAGPIE / 'VERSION.json').read_text())
spec = json.loads((MAGPIE / 'src/platform-linux/3rdparty/nvtop/nvtop.json').read_text())
pin = version['embedded_third_party']['nvtop']
if (pin['sha256'], pin['source_url']) != (spec['source-hash'], spec['source-url']):
    sys.exit('Conflicting nvtop pins')

archive = Path(sys.argv[1])
offline = os.environ.get('MAGPIE_OFFLINE') == '1'
if offline and ((ROOT / 'SOURCE_COMMIT').exists() or (ROOT / 'inputs/registry').exists()):
    if not (ROOT / 'SHA256SUMS').is_file():
        sys.exit('Missing offline input SHA256SUMS')
    for manifest in ('SHA256SUMS.sha256', 'SHA256SUMS'):
        subprocess.run(['sha256sum', '--strict', '--quiet', '-c', manifest], cwd=ROOT, check=True)
if not archive.exists():
    if offline:
        sys.exit(f'Missing offline input {archive}')
    print(f"Downloading {pin['source_url']}")
    with urllib.request.urlopen(pin['source_url'], timeout=60) as response:
        content = response.read()
    if hashlib.sha256(content).hexdigest() != pin['sha256']:
        sys.exit('Downloaded nvtop checksum mismatch')
    archive.parent.mkdir(parents=True, exist_ok=True)
    archive.write_bytes(content)
if hashlib.sha256(archive.read_bytes()).hexdigest() != pin['sha256']:
    sys.exit(f'Checksum mismatch for {archive}')

# Test the cumulative series on a disposable copy. Never patch a user's checkout.
with tempfile.TemporaryDirectory() as work:
    src = Path(work) / 'src'
    shutil.copytree(MAGPIE / 'src', src, ignore=shutil.ignore_patterns('target', '.git'))
    patches = [MAGPIE / f for f in version['local_patches']]
    if patches != sorted((MAGPIE / 'patches').glob('*.patch')):
        sys.exit('Unexpected Magpie patch series')
    for paths, flags in ((reversed(patches), ['--reverse']), (patches, [])):
        for path in paths:
            subprocess.run(['git', 'apply', '--whitespace=nowarn', *flags, path],
                           cwd=src, check=True, env=dict(os.environ, GIT_CEILING_DIRECTORIES=work))
