"""Check an extracted package documentation tree."""
from pathlib import Path
import sys

root = Path(sys.argv[1])
bundle = root / 'COMPONENTS.txt'
data = bundle.read_bytes() if bundle.exists() else b''
required = ['Staysail Systems', 'Capitar IT Group', 'Ilya Zlobintsev',
            'Advanced Micro Devices', 'app-rummage', '2026 Mission Center Developers',
            'Permission is hereby granted', 'THE SOFTWARE IS PROVIDED',
            'upower_dbus', 'Mozilla Public License', 'udisks2',
            'GNU LESSER GENERAL PUBLIC LICENSE', 'disks.proto', 'pci.ids', 'usb.ids']
missing = [s for s in required if s.encode() not in data]
if missing:
    sys.exit('Missing notices: ' + ', '.join(missing))

# Recompute only after reviewing the full locked graph and all nested notices.
import hashlib
expected = 'a674d261a860bfd5f0c95d4972d823e4b1039c83e27a2cccfbc26c7680b069a8'
if hashlib.sha256(data).hexdigest() != expected:
    sys.exit('Linux notice bundle differs from the reviewed inputs')
if not any(p.stat().st_size for p in (root / 'rust').glob('COPYRIGHT*')):
    sys.exit('Missing Rust standard library notices')
