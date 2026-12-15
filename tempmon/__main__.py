"""Entry point for BRT™ TempMon."""

from __future__ import annotations

import fcntl
import logging
import os
import signal
import sys
from pathlib import Path

from tempmon.magpie_client import default_runtime_dir
from tempmon.qt_compat import QtCore, QtWidgets
from tempmon.ui.main_window import TempMonMainWindow
from tempmon import __app_name__, __author__, __version__


def _acquire_lock():
    lock_path = default_runtime_dir() / "tempmon.lock"
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    fd = open(lock_path, "w", encoding="utf-8")
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        fd.write(str(os.getpid()))
        fd.flush()
        return fd
    except BlockingIOError:
        fd.close()
        return None


def main(argv: list[str] | None = None) -> int:
    args = sys.argv if argv is None else argv
    logging.basicConfig(
        level=os.environ.get("TEMPMON_LOG", "WARNING").upper(),
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

    lock_fd = _acquire_lock()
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
