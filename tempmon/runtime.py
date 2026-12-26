"""Private Linux runtime directories for IPC and the instance lock."""
from contextlib import contextmanager
import os
from pathlib import Path
import stat


@contextmanager
def private_directory(path: Path):
    uid = os.getuid()
    if not path.is_absolute() or '..' in path.parts or len(os.fsencode(path)) > 68:
        raise PermissionError("Invalid runtime path")
    flags = os.O_DIRECTORY | os.O_NOFOLLOW | os.O_RDONLY
    fd = os.open('/', flags)
    try:
        for name in path.parts[1:]:
            parent = os.fstat(fd)
            if parent.st_uid not in (0, uid) or (
                    parent.st_mode & 0o022 and not parent.st_mode & stat.S_ISVTX):
                raise PermissionError("Unsafe runtime parent")
            child = os.open(name, flags, dir_fd=fd)
            os.close(fd)
            fd = child
        info = os.fstat(fd)
        if info.st_uid != uid or stat.S_IMODE(info.st_mode) != 0o700:
            raise PermissionError("Runtime directory must be private")
        yield fd
    finally:
        os.close(fd)


def default_runtime_dir() -> Path:
    uid = os.getuid()
    for path in (Path(os.getenv('XDG_RUNTIME_DIR', '')), Path(f'/run/user/{uid}')):
        try:
            with private_directory(path):
                return path
        except OSError:
            continue
    path = Path(f'/tmp/tempmon-runtime-{uid}')
    tmp = path.parent.lstat()
    if not stat.S_ISDIR(tmp.st_mode) or tmp.st_uid or not tmp.st_mode & stat.S_ISVTX:
        raise PermissionError("No safe runtime directory")
    path.mkdir(mode=0o700, exist_ok=True)
    with private_directory(path):
        return path
