"""Stage the Linux corresponding source from a clean Git revision and pinned archives."""
from pathlib import Path
import gzip
import hashlib
import json
import shutil
import subprocess
import sys
import tarfile
import tempfile

from component_notices import HOME, LOCK, M, ROOT, archive, checked


def export(repo, revision, dest, files):
    dest.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryFile() as stream:
        subprocess.run(['git', 'archive', revision, '--', *files], cwd=repo, stdout=stream, check=True)
        stream.seek(0)
        with tarfile.open(fileobj=stream) as tar:
            tar.extractall(dest, filter='data')


def linux_archive(path, target):
    """Remove unused native objects and test fixtures, preserving notice files."""
    if path.name.rsplit('-', 1)[0] not in {'ring', 'nng-c-sys', 'ureq', 'vcpkg', 'libloading'}:
        shutil.copy(path, target)
        return
    with tarfile.open(path) as src, target.open('wb') as out, gzip.GzipFile(
            filename='', mode='wb', fileobj=out, mtime=0) as zipped, tarfile.open(
            mode='w', fileobj=zipped) as dst:
        for item in src:
            name = item.name
            if (name.endswith(('.dll', '.lib', '.exe', '.o', '.key', '.key.enc'))
                    or '/test-data/' in name or '/transport/testdata/' in name
                    or ('/mbedtls-' in name and not Path(name).name.startswith('LICENSE'))):
                continue
            dst.addfile(item, src.extractfile(item) if item.isfile() else None)


def stage(dest, nvtop):
    if subprocess.check_output(['git', 'status', '--porcelain'], cwd=ROOT):
        sys.exit('Commit changes before staging sources')
    rev = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()
    dest.mkdir()
    export(ROOT, rev, dest, [
        'LICENSE', 'COPYRIGHT', 'CHANGELOG.md', 'README.md', 'THIRD_PARTY_NOTICES.md',
        'REBUILD.md', 'docs/storage-example.json', 'tempmon', 'tempmon_linux.py', 'assets/tempmon.svg', 'integration',
        '*_linux.sh', 'third_party/magpie', 'scripts/*.sh', 'scripts/*.py', 'tests',
        ':!scripts/run_benchmarks.py'])
    (dest / 'SOURCE_COMMIT').write_text(rev + '\n')
    inputs = dest / 'inputs'
    registry = inputs / 'registry'
    registry.mkdir(parents=True)
    spec = json.loads((M / 'platform-linux/3rdparty/nvtop/nvtop.json').read_text())
    shutil.copyfile(checked(nvtop, spec['source-hash']), inputs / 'nvtop.tar.gz')
    metadata = json.loads(subprocess.check_output([
        'cargo', 'metadata', '--format-version', '1', '--frozen',
        '--filter-platform', 'x86_64-unknown-linux-gnu'], cwd=M))
    required = {(p['name'], p['version']) for p in metadata['packages']}
    index = HOME / 'registry/index/index.crates.io-1949cf8c6b5b557f/.cache'
    lock = dest / M.relative_to(ROOT) / 'Cargo.lock'
    original = lock.read_text()
    (inputs / 'Cargo.lock.upstream').write_text(original)
    updated = original
    for key, package in LOCK.items():
        name, version = key
        if 'checksum' not in package:
            continue
        # Cargo resolves the whole lock. Only Linux requires source archives.
        prefix = str(len(name)) if len(name) < 3 else (
            '3/' + name[0] if len(name) == 3 else name[:2] + '/' + name[2:4])
        path = Path(prefix, name)
        records = (index / path).read_bytes().split(b'\0')
        line = records[records.index(version.encode()) + 1]
        entry = json.loads(line)
        if (entry['name'], entry['vers'], entry['cksum']) != (*key, package['checksum']):
            raise ValueError(f'Bad registry entry for {key}')
        if key in required:
            src = archive(*key)
            linux_archive(src, registry / src.name)
            digest = hashlib.sha256((registry / src.name).read_bytes()).hexdigest()
            updated = updated.replace(package['checksum'], digest)
            line = line.replace(package['checksum'].encode(), digest.encode())
        target = registry / 'index' / path
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open('ab') as out:
            out.write(line + b'\n')
    lock.write_text(updated)
    url, revision = LOCK['upower_dbus', '0.3.2']['source'][4:].split('?rev=')
    revision = revision.split('#')[0]
    checkout = next((HOME / 'git/checkouts').glob('*/' + revision[:7]))
    export(checkout, revision, inputs / 'git', ['upower', 'LICENSE.md', 'Cargo.toml'])
    up = inputs / 'git/upower'
    # Directory sources cannot inherit dependencies from the omitted workspace.
    manifest = up / 'Cargo.toml'
    shutil.copy(manifest, up / 'Cargo.toml.orig')
    manifest.write_text(manifest.read_text().replace('serde.workspace = true',
                        'serde = { version = "1.0", features = ["derive"] }')
                        .replace('zbus.workspace = true', 'zbus = "5.14.0"'))
    checks = {str(f.relative_to(up)): hashlib.sha256(f.read_bytes()).hexdigest()
              for f in sorted(up.rglob('*')) if f.is_file()}
    (up / '.cargo-checksum.json').write_text(json.dumps({'files': checks, 'package': None}))
    (dest / '.cargo').mkdir()
    (dest / '.cargo/config.toml').write_text(f"""
[source.crates-io]
replace-with = "local"
[source.local]
local-registry = "inputs/registry"
[source.upower]
git = "{url}"
rev = "{revision}"
replace-with = "bindings"
[source.bindings]
directory = "inputs/git"
[net]
offline = true
""")
    with (dest / 'SHA256SUMS').open('w') as sums:
        for path in sorted(dest.rglob('*')):
            if path.is_file() and path != dest / 'SHA256SUMS':
                print(hashlib.sha256(path.read_bytes()).hexdigest(), ' ' + str(path.relative_to(dest)), file=sums)

    digest = hashlib.sha256((dest / 'SHA256SUMS').read_bytes()).hexdigest()
    (dest / 'SHA256SUMS.sha256').write_text(f'{digest}  SHA256SUMS\n')


if __name__ == '__main__':
    stage(Path(sys.argv[1]), Path(sys.argv[2]))
