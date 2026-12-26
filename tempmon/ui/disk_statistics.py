"""Lazily constructed per-device block statistics."""
from tempmon.disk_stats import NS, Statistics
from tempmon.i18n import tr
from tempmon.qt_compat import QtCore, QtWidgets


def number(value):
    if 0 < value < 0.01:
        return "<0" + tr(".") + "01"
    return f"{value:.2f}".rstrip("0").rstrip(".").replace(".", tr("."))


def iec(value, rate=False):
    if value is None:
        return "—"
    units = tr("B KiB MiB GiB TiB PiB EiB").split()
    for unit in units:
        if value < 1024 or unit == units[-1]:
            break
        value /= 1024
    return f"{number(value)} {unit}" + (tr("/s") if rate else "")


def duration(ns):
    minutes, seconds = divmod(ns // NS, 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours:02}:{minutes:02}:{seconds:02}"


def percent(value):
    return "—" if value is None else number(value) + "%"


class StatisticsPanel(QtWidgets.QWidget):
    def __init__(self):
        super().__init__()
        grid = QtWidgets.QGridLayout(self)
        grid.setContentsMargins(0, 4, 0, 0)
        grid.setVerticalSpacing(3)
        self.cells = []
        for i in range(6):
            row = []
            for j in range(3):
                cell = QtWidgets.QLabel()
                cell.setObjectName("sec" if not i else "val" if j else "dim")
                cell.setWordWrap(True)
                if j:
                    cell.setAlignment(QtCore.Qt.AlignmentFlag.AlignRight |
                                      QtCore.Qt.AlignmentFlag.AlignVCenter)
                grid.addWidget(cell, i, j)
                row.append(cell)
            self.cells.append(row)
        for j in range(3):
            grid.setColumnStretch(j, 1)
        self.summary = QtWidgets.QLabel()
        self.summary.setWordWrap(True)
        self.summary.setObjectName("dim")
        grid.addWidget(self.summary, 6, 0, 1, 3)
        self.writes = QtWidgets.QLabel()
        self.writes.setWordWrap(True)
        self.writes.setTextFormat(QtCore.Qt.TextFormat.PlainText)
        grid.addWidget(self.writes, 7, 0, 1, 3)
        self.configure = QtWidgets.QPushButton()
        self.configure.setObjectName("linkbtn")
        grid.addWidget(self.configure, 8, 0, 1, 2, QtCore.Qt.AlignmentFlag.AlignLeft)
        self.reset = QtWidgets.QPushButton()
        self.reset.setObjectName("linkbtn")
        grid.addWidget(self.reset, 8, 2, 1, 1, QtCore.Qt.AlignmentFlag.AlignRight)

    def render(self, stats: Statistics | None, pending: bool, stale: bool):
        self.reset.setText(tr("Reset"))
        self.reset.setVisible(stats is not None)
        self.reset.setEnabled(bool(stats and stats.session and not pending and not stale))
        for row in self.cells:
            for cell in row:
                cell.setVisible(stats is not None and not pending)
        if pending or not stats:
            self.summary.setText(tr("Waiting for a new sample") if pending else
                                 tr("No validated block statistics"))
            return
        s = stats
        labels = ("", tr("Session"), tr("Kernel totals"), tr("Min"), tr("Average"), tr("Max"))
        values = (None, s.session, s.kernel, s.minimum, s.average, s.maximum)
        for i, (row, label, pair) in enumerate(zip(self.cells, labels, values)):
            row[0].setText(label)
            for j, header in enumerate((tr("Read"), tr("Write"))):
                row[j+1].setText(header if not i else iec(pair[j] if pair else None, i >= 3))
        tip = tr("Block device since registration or reset. Excludes SMART and NAND statistics.")
        for cell in self.cells[2]:
            cell.setToolTip(tip)

        def coverage(t):
            return percent(100*t/s.elapsed if s.elapsed else None)

        lines = [
            tr("Busy (avg / max) {0} / {1}", percent(s.busy_avg), percent(s.busy_max)),
            tr("Observed {0} · Gaps {1}", duration(s.elapsed), s.gaps),
            tr("Coverage (rates / busy) {0} / {1}", coverage(s.covered), coverage(s.busy_covered)),
        ]
        if s.gaps:
            lines.append(tr("Averages exclude gaps. Session bytes may include them."))
        if s.clipped:
            lines.append(tr("Busy capped at 100% in {0} intervals", s.clipped))
        if s.reason == "counter":
            lines.append(tr("New session after counter reset"))
        elif s.reason == "device":
            lines.append(tr("New device generation"))
        if stale or s.stale:
            lines.append(tr("Stale data") if stale or s.session else tr("Waiting for a new sample"))
        self.summary.setText("\n".join(lines))
