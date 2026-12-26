"""Generate the Linux notice bundle from release inputs before packaging."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tarfile
import tomllib

ROOT = Path(__file__).resolve().parents[1]
M = ROOT / 'third_party/magpie/src'
LINUX = M / 'platform-linux'
INPUT = ROOT / 'inputs'
HOME = Path(os.environ.get('CARGO_HOME', Path.home() / '.cargo'))
EXTRA = M.parent / 'notices'
LOCK = {(p['name'], p['version']): p for p in tomllib.loads((M / 'Cargo.lock').read_text())['package']}


# Keep upstream archive identities in the index after Linux-only repacking.
ORIGINAL = INPUT / 'Cargo.lock.upstream'
ORIGINS = {(p['name'], p['version']): p for p in tomllib.loads(
    ORIGINAL.read_text())['package']} if ORIGINAL.is_file() else LOCK


def graph(edges):
    lines = subprocess.check_output([
        'cargo', 'tree', '--locked', '--offline', '--target', 'x86_64-unknown-linux-gnu',
        '-p', 'magpie', '-e', edges, '--prefix', 'none', '--format', '{p}'], cwd=M, text=True)
    return set(re.findall(r'^(\S+) v(\S+)', lines, re.M))


def checked(path, digest):
    if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
        raise ValueError(f'Checksum mismatch: {path.name}')
    return path


def archive(name, version):
    filename = f'{name}-{version}.crate'
    path = INPUT / 'registry' / filename
    if not path.exists():
        path = HOME / 'registry/cache/index.crates.io-1949cf8c6b5b557f' / filename
    return checked(path, LOCK[name, version]['checksum'])


def selection(expr):
    # The locked graph uses slash for historical alternatives.
    if expr == '(MIT OR Apache-2.0) AND Unicode-3.0':
        return 'MIT AND Unicode-3.0'
    if ' AND ' in expr:
        return expr
    choices = re.split(r'\s*(?:/| OR )\s*', expr)
    return 'MIT' if 'MIT' in choices else choices[0]


def generate():
    yield (EXTRA / 'Linux.md').read_bytes()
    normal = graph('normal,no-proc-macro')
    for name, version in sorted(graph('normal,build')):
        key = name, version
        label = f'{name}-{version}'
        scope = 'normal' if key in normal else 'build/macro'
        package = LOCK[key]
        source = ORIGINS[key].get('checksum', package.get('source', 'workspace'))
        files = {}
        if 'checksum' in package:
            with tarfile.open(archive(*key)) as tar:
                info = tomllib.loads(tar.extractfile(label + '/Cargo.toml').read().decode())['package']
                expr = info['license']
                grant = selection(expr)
                for member in tar:
                    if member.isfile() and re.match('licen[cs]e|notice|copying|copyright|unlicense',
                                                    Path(member.name).name, re.I):
                        files[member.name] = tar.extractfile(member).read()
                if not files:
                    files['upstream supplement'] = (EXTRA / (label + '.license')).read_bytes()
        elif name == 'upower_dbus':
            expr, grant = 'MIT (manifest)', 'MPL-2.0 (file headers)'
            path = INPUT / 'git/upower'
            if not path.exists():
                path = next((HOME / 'git/checkouts').glob('*/eed01dd/upower'))
            files['upower/LICENSE'] = (path / 'LICENSE').read_bytes()
            for item in sorted(path.glob('src/*.rs')):
                files[item.name] = b''.join(item.read_bytes().splitlines(True)[:2])
        elif name == 'app-rummage':
            expr = grant = 'MIT'
            files['app-rummage/LICENSE'] = (LINUX / 'crates/app-rummage/LICENSE').read_bytes()
        else:
            expr = grant = 'GPL-3.0-or-later (Magpie source, see LICENSE.Magpie)'
        yield f'\n## {label} | {scope} | {expr} | selected {grant} | {source}'.encode()
        for path, data in sorted(files.items()):
            yield path.encode() + b'\n' + data

    for item in [LINUX / 'src/gpus/run_forked.rs', *sorted((M / 'types/src').glob('*.proto'))]:
        yield item.name.encode() + b'\n' + item.read_bytes().split(b'*/', 1)[0] + b'*/'
    for item in sorted((LINUX / 'hwdb').glob('*.hwdb')):
        yield item.name.encode() + b'\n' + item.read_bytes().split(b'\n\n', 1)[0]
    nv = LINUX / '3rdparty/nvtop'
    spec = json.loads((nv / 'nvtop.json').read_text())
    yield ('nvtop ' + spec['directory'] + ' ' + spec['source-hash']).encode()
    path = Path(os.environ.get('NVTOP_ARCHIVE', INPUT / 'nvtop.tar.gz'))
    with tarfile.open(checked(path, spec['source-hash'])) as tar:
        for member in tar:
            if member.isfile() and member.name.endswith(('.c', '.h')):
                yield from headers(member.name, tar.extractfile(member).read())
    for patch in spec['patches']:
        yield from headers(patch, re.sub(rb'^\+', b'', (nv / patch).read_bytes(), flags=re.M))


def headers(name, data):
    for block in re.findall(rb'/\*.*?\*/', data, re.S):
        if re.search(b'copyright|license|permission is hereby', block, re.I):
            yield name.encode() + b'\n' + block


if __name__ == '__main__':
    (ROOT / 'share').mkdir(exist_ok=True)
    (ROOT / 'share/COMPONENTS.txt').write_bytes(b'\n\n'.join(generate()) + b'\n')
