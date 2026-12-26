"""Theme detection and QSS stylesheets (KDE Light/Dark auto-adaptation)."""

from __future__ import annotations

from dataclasses import dataclass

from tempmon.qt_compat import QtGui, QtWidgets


@dataclass(frozen=True)
class PaletteTheme:
    is_dark: bool
    bg: str
    card_bg: str
    card_border: str
    sub_bg: str
    text: str
    subtext: str
    accent: str
    title: str
    bar_bg: str
    btn_bg: str
    btn_hover: str
    danger_bg: str
    danger_fg: str
    ok_fg: str
    warn_fg: str


DARK_THEME = PaletteTheme(
    is_dark=True,
    bg="#1e1e2e",
    card_bg="#26263b",
    card_border="#363850",
    sub_bg="#1b1b2b",
    text="#cdd6f4",
    subtext="#a6adc8",
    accent="#89b4fa",
    title="#cba6f7",
    bar_bg="#313244",
    btn_bg="#3b3d52",
    btn_hover="#4c4f69",
    danger_bg="#382534",
    danger_fg="#f38ba8",
    ok_fg="#a6e3a1",
    warn_fg="#f9e2af",
)

LIGHT_THEME = PaletteTheme(
    is_dark=False,
    bg="#eff1f5",
    card_bg="#ffffff",
    card_border="#d8dde8",
    sub_bg="#f6f7fb",
    text="#2c3040",
    subtext="#5c6278",
    accent="#1e66f5",
    title="#7239ea",
    bar_bg="#e2e6f0",
    btn_bg="#e4e8f2",
    btn_hover="#d5dbe8",
    danger_bg="#fde8ed",
    danger_fg="#d20f39",
    ok_fg="#40a02b",
    warn_fg="#df8e1d",
)


def detect_system_dark(app: QtWidgets.QApplication | None = None) -> bool:
    inst = app or QtWidgets.QApplication.instance()
    if isinstance(inst, QtWidgets.QApplication):
        try:
            hints = inst.styleHints()
            if hasattr(hints, "colorScheme"):
                scheme = hints.colorScheme()
                from tempmon.qt_compat import QtCore

                if scheme == QtCore.Qt.ColorScheme.Dark:
                    return True
                if scheme == QtCore.Qt.ColorScheme.Light:
                    return False
        except Exception:
            pass
        pal = inst.palette()
        win_col = pal.color(QtGui.QPalette.ColorRole.Window)
        return win_col.lightness() < 128
    return True


def resolve_theme(mode: str, app: QtWidgets.QApplication | None = None) -> PaletteTheme:
    if mode == "dark":
        return DARK_THEME
    if mode == "light":
        return LIGHT_THEME
    return DARK_THEME if detect_system_dark(app) else LIGHT_THEME


def build_stylesheet(t: PaletteTheme) -> str:
    return f"""
        QMainWindow, QWidget#root, QScrollArea, QWidget#scrollContent, QDialog {{
            background-color: {t.bg};
            color: {t.text};
            font-family: 'Noto Sans', 'Inter', sans-serif;
        }}
        QScrollArea {{
            border: none;
        }}
        QFrame#card {{
            background-color: {t.card_bg};
            border: 1px solid {t.card_border};
            border-radius: 10px;
        }}
        QFrame#subbox {{
            background-color: {t.sub_bg};
            border: 1px solid {t.card_border};
            border-radius: 8px;
        }}
        QLabel#title {{
            color: {t.title};
            font-size: 16px;
            font-weight: 700;
        }}
        QLabel#sub {{
            color: {t.subtext};
            font-size: 11px;
        }}
        QLabel#sec {{
            color: {t.accent};
            font-size: 13px;
            font-weight: 700;
        }}
        QLabel#val {{
            color: {t.text};
            font-size: 12px;
            font-weight: 600;
        }}
        QLabel#smartAlert {{
            color: {t.warn_fg if t.is_dark else "#884600"};
            font-weight: 700;
        }}
        QTableWidget, QHeaderView::section {{
            background-color: {t.card_bg};
            color: {t.text};
            gridline-color: {t.card_border};
            padding: 2px;
        }}
        QLabel#dim {{
            color: {t.subtext};
            font-size: 11px;
        }}
        QProgressBar {{
            background-color: {t.bar_bg};
            border: none;
            border-radius: 4px;
            height: 7px;
            text-align: center;
        }}
        QProgressBar::chunk {{
            background-color: {t.accent};
            border-radius: 4px;
        }}
        QPushButton {{
            background-color: {t.btn_bg};
            color: {t.text};
            border: none;
            border-radius: 7px;
            padding: 5px 11px;
            font-size: 11px;
            font-weight: 600;
        }}
        QPushButton:hover {{
            background-color: {t.btn_hover};
        }}
        QPushButton#linkbtn {{
            background-color: transparent;
            color: {t.accent};
            padding: 2px 4px;
            font-size: 11px;
            text-align: left;
        }}
        QPushButton#linkbtn:hover {{
            text-decoration: underline;
        }}
        QPushButton#danger {{
            background-color: {t.danger_bg};
            color: {t.danger_fg};
        }}
        QPushButton#danger:hover {{
            background-color: {t.btn_hover};
        }}
        QCheckBox, QRadioButton {{
            color: {t.text};
            font-size: 12px;
        }}
        QComboBox, QSpinBox, QDoubleSpinBox {{
            background-color: {t.sub_bg};
            color: {t.text};
            border: 1px solid {t.card_border};
            border-radius: 6px;
            padding: 3px 6px;
        }}
    """
