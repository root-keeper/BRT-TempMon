"""Qt6 compatibility layer (PyQt6 primary with PySide6 fallback)."""

from __future__ import annotations

try:
    from PyQt6 import QtCore, QtGui, QtWidgets
    from PyQt6.QtCore import pyqtSignal as Signal
    from PyQt6.QtCore import pyqtSlot as Slot

    QT_BINDING = "PyQt6"
    QT_VERSION = QtCore.QT_VERSION_STR
    BINDING_VERSION = QtCore.PYQT_VERSION_STR
except ImportError:
    from PySide6 import QtCore, QtGui, QtWidgets  # type: ignore[no-redef]
    from PySide6.QtCore import Signal, Slot  # type: ignore[no-redef]
    import PySide6  # type: ignore[import-not-found]

    QT_BINDING = "PySide6"
    QT_VERSION = QtCore.qVersion()
    BINDING_VERSION = getattr(PySide6, "__version__", "unknown")

__all__ = [
    "QtCore",
    "QtGui",
    "QtWidgets",
    "Signal",
    "Slot",
    "QT_BINDING",
    "QT_VERSION",
    "BINDING_VERSION",
]
