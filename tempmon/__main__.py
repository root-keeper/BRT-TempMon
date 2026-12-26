"""Entry point for BRT™ TempMon."""

from __future__ import annotations

import fcntl
import logging
import os
import re
import signal
import stat
import sys

from tempmon.settings import TempMonSettings
from tempmon.i18n import set_language, tr
from tempmon.runtime import default_runtime_dir, private_directory
from tempmon.qt_compat import QtCore, QtWidgets
from tempmon.ui.main_window import TempMonMainWindow
from tempmon import __app_name__, __author__, __version__


def _remove_crashed_sockets(directory: int, lock: int) -> None:
    """Only reclaim a previous lock holder's private sockets after its exit."""
    previous = os.pread(lock, 12, 0)
    if not re.fullmatch(rb"[1-9][0-9]{0,8}", previous):
        return
    pid = int(previous)
    try:
        os.stat(f"/proc/{pid}")
    except FileNotFoundError:
        pass
    else:
        return
    pattern = re.compile(rf"tempmon-magpie-{pid}-[0-9a-f]{{8}}\.ipc")
    for name in os.listdir(directory):
        if pattern.fullmatch(name):
            try:
                info = os.stat(name, dir_fd=directory, follow_symlinks=False)
                if stat.S_ISSOCK(info.st_mode) and info.st_uid == os.getuid() and info.st_nlink == 1:
                    os.unlink(name, dir_fd=directory)
            except FileNotFoundError:
                pass


def _acquire_lock():
    with private_directory(default_runtime_dir()) as directory:
        return _lock_in_directory(directory)


def _lock_in_directory(directory: int):
    raw = os.open("tempmon.lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK,
                  0o600, dir_fd=directory)
    try:
        info = os.fstat(raw)
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                or info.st_nlink != 1 or stat.S_IMODE(info.st_mode) not in (0o600, 0o640, 0o644)):
            raise PermissionError("Unsafe TempMon lock file")
        try:
            fcntl.flock(raw, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            os.close(raw)
            return None
        # Older versions created a readable PID file under the user's umask.
        if stat.S_IMODE(info.st_mode) != 0o600:
            os.fchmod(raw, 0o600)
        try:
            _remove_crashed_sockets(directory, raw)
        except OSError as exc:
            logging.warning("Could not clean stale TempMon sockets: %s", exc)
        os.ftruncate(raw, 0)
        os.write(raw, str(os.getpid()).encode())
        return os.fdopen(raw, "r+")
    except BaseException:
        os.close(raw)
        raise


def main(argv: list[str] | None = None) -> int:
    args = sys.argv if argv is None else argv
    logging.basicConfig(
        level=os.environ.get("TEMPMON_LOG", "WARNING").upper(),
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

    try:
        lock_fd = _acquire_lock()
    except OSError:
        set_language(TempMonSettings.load().language, QtCore.QLocale.system().name())
        print(tr("Cannot start TempMon. Check the private runtime directory and lock file."),
              file=sys.stderr)
        return 1
    if lock_fd is None:
        return 0

    minimized = "--minimized" in args

    app = QtWidgets.QApplication(args)
    app.setQuitOnLastWindowClosed(False)
    app.setApplicationName(__app_name__)
    app.setApplicationVersion(__version__)
    app.setOrganizationName(__author__)
    app.setDesktopFileName("tempmon")

    win = TempMonMainWindow(start_minimized=minimized)
    if not minimized:
        win.show()

    def _sig_handler(*_args) -> None:
        win.quit_app()

    signal.signal(signal.SIGINT, _sig_handler)
    signal.signal(signal.SIGTERM, _sig_handler)

    # Keep Python signal loop responsive during Qt event loop
    sig_pump = QtCore.QTimer()
    sig_pump.start(250)
    sig_pump.timeout.connect(lambda: None)

    rc = app.exec()
    lock_fd.close()
    return int(rc)


if __name__ == "__main__":
    raise SystemExit(main())
