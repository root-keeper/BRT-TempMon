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
