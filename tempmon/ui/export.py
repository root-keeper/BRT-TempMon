"""User-initiated Linux storage export. No worker calls or persistent state."""
import os
from pathlib import Path
import secrets
import stat
import time

from tempmon.diagnostics import export_json
from tempmon.i18n import tr
from tempmon.qt_compat import QtWidgets


def _target(directory, name):
    try:
        info = os.stat(name, dir_fd=directory, follow_symlinks=False)
    except FileNotFoundError:
        return None
    if not stat.S_ISREG(info.st_mode):
        raise OSError("Not a regular file")
    return info.st_dev, info.st_ino, info.st_ctime_ns


def save_atomic(path: Path, data: bytes, confirm) -> bool:
    """Pin the destination directory and never open the destination for writing."""
    flags = os.O_DIRECTORY | os.O_NOFOLLOW | os.O_PATH
    path = path.absolute()
    directory = os.open(path.anchor, flags)
    try:
        for part in path.parent.parts[1:]:
            child = os.open(part, flags, dir_fd=directory)
            os.close(directory)
            directory = child
        original = _target(directory, path.name)
        if original and not confirm():
            return False
        temp = ".tempmon-" + secrets.token_hex(16)
        fd = os.open(temp, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600, dir_fd=directory)
        try:
            with os.fdopen(fd, "wb") as stream:
                if stream.write(data) != len(data):
                    raise OSError("Short write")
                stream.flush()
                os.fsync(stream.fileno())
            if original is None:
                # A file appearing after the check must never be overwritten.
                os.link(temp, path.name, src_dir_fd=directory, dst_dir_fd=directory,
                        follow_symlinks=False)
            else:
                if _target(directory, path.name) != original:
                    raise OSError("Destination changed")
                os.replace(temp, path.name, src_dir_fd=directory, dst_dir_fd=directory)
                temp = None
        finally:
            if temp is not None:
                os.unlink(temp, dir_fd=directory)
        return True
    finally:
        os.close(directory)


def export_dialog(window, selected=None):
    box = QtWidgets.QMessageBox
    buttons = box.StandardButton
    title = tr("De-identified diagnostic export")
    now = time.time()
    data = export_json(window._last_good, window.smart, window.settings, window._write_overrides,
                       offline=window.disks_card.offline, now=now, monotonic=time.monotonic(),
                       selected=selected)
    preview = box(window)
    preview.setWindowTitle(title)
    preview.setText(tr("JSON includes drive statistics, cached SMART and write warnings. "
                       "Model, capacity, time and usage may identify your system. "
                       "Choosing a destination can cause disk activity."))
    # Keep large ATA tables in separate text blocks for Qt layout.
    preview.setDetailedText(data.decode("utf-8").replace("},{", "},\n{"))
    preview.setStandardButtons(buttons.Save | buttons.Cancel)
    preview.setDefaultButton(buttons.Cancel)
    preview.button(buttons.Save).setText(tr("Save"))
    preview.button(buttons.Cancel).setText(tr("Cancel"))
    decision = preview.exec()
    preview.deleteLater()
    if decision != buttons.Save:
        return
    dialog = QtWidgets.QFileDialog
    options = (dialog.Option.DontUseNativeDialog | dialog.Option.DontResolveSymlinks
               | dialog.Option.DontConfirmOverwrite)
    name = time.strftime("tempmon-%Y%m%d-%H%M%SZ.json", time.gmtime(now))
    path, _ = dialog.getSaveFileName(window, title, name, "JSON (*.json)", options=options)
    if not path:
        return

    def confirm():
        return box.question(window, title, tr("Replace the existing file?"),
                            buttons.Yes | buttons.No, buttons.No) == buttons.Yes

    try:
        saved = save_atomic(Path(path), data, confirm)
    except OSError:
        box.warning(window, title, tr("Could not save JSON. Check permissions, free space and symbolic links."))
        return
    if saved:
        box.information(window, title, tr("Diagnostic JSON saved."))


def populate_menu(window):
    menu = window.export_menu
    menu.clear()
    snap = window._last_good
    if not snap or not snap.disks:
        menu.addAction(tr("No drives available")).setEnabled(False)
        return
    menu.addAction(tr("All drives")).triggered.connect(lambda: export_dialog(window))
    menu.addSeparator()

    def select(key, generation):
        current = window._last_good
        matches = [d for d in current.disks if d.disk_id == key] if current else []
        if (len(matches) != 1 or generation is None or window.smart.current.get(key) != generation):
            QtWidgets.QMessageBox.warning(window, tr("De-identified diagnostic export"),
                                         tr("Drive changed. Select it again."))
            return
        export_dialog(window, matches[0])

    for disk in snap.disks:
        key = disk.disk_id
        action = menu.addAction(key.replace("&", "&&"))
        action.triggered.connect(
            lambda checked=False, k=key, g=window.smart.current.get(key): select(k, g))
