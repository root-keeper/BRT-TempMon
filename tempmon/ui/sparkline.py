"""Lightweight QPainter mini sparkline widget for bounded metric history."""

from __future__ import annotations

from collections.abc import Sequence

from tempmon.qt_compat import QtCore, QtGui, QtWidgets


class SparklineWidget(QtWidgets.QWidget):
    """Draws a crisp anti-aliased mini history chart with minimal CPU cost."""

    def __init__(
        self,
        color: str = "#89b4fa",
        max_value: float = 100.0,
        parent: QtWidgets.QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._values: list[float] = []
        self._color = QtGui.QColor(color)
        self._bg_color = QtGui.QColor(0, 0, 0, 22)
        self._max_value = max_value
        self.setFixedHeight(28)
        self.setMinimumWidth(90)

    def set_theme_colors(self, line_color: str, bg_color: str) -> None:
        self._color = QtGui.QColor(line_color)
        self._bg_color = QtGui.QColor(bg_color)
        self.update()

    def set_values(self, values: Sequence[float], max_value: float | None = None) -> None:
        self._values = list(values)
        if max_value is not None and max_value > 0:
            self._max_value = max_value
        self.update()

    def paintEvent(self, event: QtGui.QPaintEvent) -> None:  # noqa: N802
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing, True)

        rect = QtCore.QRectF(0.5, 0.5, max(1.0, self.width() - 1.0), max(1.0, self.height() - 1.0))
        p.setPen(QtCore.Qt.PenStyle.NoPen)
        p.setBrush(self._bg_color)
        p.drawRoundedRect(rect, 4, 4)

        vals = self._values
        if len(vals) < 2:
            p.end()
            return

        vmax = max(self._max_value, max(vals), 1.0)
        w = rect.width() - 4.0
        h = rect.height() - 4.0
        x0 = 2.0
        y0 = 2.0

        path = QtGui.QPainterPath()
        n = len(vals)
        for i, v in enumerate(vals):
            x = x0 + (w * i / (n - 1))
            clamped = max(0.0, min(vmax, v))
            y = y0 + h * (1.0 - clamped / vmax)
            if i == 0:
                path.moveTo(x, y)
            else:
                path.lineTo(x, y)

        fill_path = QtGui.QPainterPath(path)
        fill_path.lineTo(x0 + w, y0 + h)
        fill_path.lineTo(x0, y0 + h)
        fill_path.closeSubpath()

        fill_col = QtGui.QColor(self._color)
        fill_col.setAlpha(45)
        p.fillPath(fill_path, fill_col)

        pen = QtGui.QPen(self._color, 1.5)
        p.setPen(pen)
        p.setBrush(QtCore.Qt.BrushStyle.NoBrush)
        p.drawPath(path)
        p.end()
