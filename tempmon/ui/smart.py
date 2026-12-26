"""Presentation of the last manual UDisks2 reading."""
import time

from tempmon.i18n import tr
from tempmon.models import AtaAttribute, DiskSmartSnapshot
from tempmon.qt_compat import QtCore, QtWidgets


def number(value, suffix=""):
    if value is None:
        return tr("N/A")
    return tr("Unknown") if value < 0 else f"{value}{suffix}"


def temperature(kelvin):
    return f"{kelvin - 273.15:.2f} °C" if kelvin else tr("N/A")


def timestamp(seconds):
    if not seconds:
        return tr("Unknown")
    try:
        return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(seconds))
    except (ValueError, OverflowError, OSError):
        return tr("Unknown")


def freshness(s, failed):
    now = int(time.time())
    age = now - s.updated if s.updated else -1
    stale = failed or age >= 3600 or now - s.received >= 3600
    return (tr("Stale") if stale else "", tr("{0} s", age) if age >= 0 else tr("Unknown"))


def ata_row(a: AtaAttribute):
    pretty = tr("N/A")
    if a.pretty is not None:
        if a.unit == 1:
            pretty = str(a.pretty)
        elif a.unit == 2:
            pretty = str(a.pretty) + tr(" ms")
        elif a.unit == 3:
            pretty = tr("{0} sectors", a.pretty)
        elif a.unit == 4:
            pretty = temperature(a.pretty / 1000)
    return (number(a.id), a.name or tr("Unknown"), number(a.value), number(a.worst),
            number(a.threshold), pretty, f"0x{a.flags:04X}" if a.flags is not None else tr("N/A"))


def details(s: DiskSmartSnapshot):
    yield tr("Received"), timestamp(s.received)
    yield tr("Source updated"), timestamp(s.updated)
    if s.truncated:
        yield tr("Truncated"), ""
    yield tr("Power-on hours"), (str(s.powered_seconds // 3600)
                                 if s.powered_seconds is not None else tr("Unknown"))
    yield tr("Last SMART self-test: {0}", tr(s.test_result) if s.test_result else tr("N/A")), ""
    if s.interface == "NVMe":
        for label, value, suffix in (
            (tr("Endurance used (vendor estimate)"), s.percent_used, "%"),
            (tr("Available spare"), s.avail_spare, "%"),
            (tr("Spare threshold"), s.spare_thresh, "%"),
            (tr("Controller busy"), s.ctrl_busy_minutes, tr(" min")),
            (tr("Power cycles"), s.power_cycles, ""),
            (tr("Unsafe shutdowns"), s.unsafe_shutdowns, ""),
            (tr("Media errors"), s.media_errors, ""),
            (tr("Error log entries"), s.num_err_log_entries, ""),
            (tr("SMART Host Reads"), s.total_read_bytes, tr(" bytes")),
            (tr("SMART Host Writes"), s.total_written_bytes, tr(" bytes")),
            (tr("Warning time"), s.warn_composite_temp_time, tr(" min")),
            (tr("Critical time"), s.crit_composite_temp_time, tr(" min")),
        ):
            yield label, number(value, suffix)
        yield tr("Composite warning threshold"), temperature(s.warn_composite_temp_thresh)
        yield tr("Composite critical threshold"), temperature(s.crit_composite_temp_thresh)
        for k in s.sensors:
            yield tr("Sensor (index unknown)"), temperature(k)


class SmartDialog(QtWidgets.QDialog):
    def __init__(self, parent, s, failed=False):
        super().__init__(parent)
        self.data = s
        self.setAttribute(QtCore.Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setWindowTitle(f"SMART · {s.disk_id} · {s.interface}")
        self.resize(400, 520)
        layout = QtWidgets.QVBoxLayout(self)
        self.age = QtWidgets.QLabel()
        self.age.setWordWrap(True)
        layout.addWidget(self.age)
        self.refresh(s, failed)
        scroll = QtWidgets.QScrollArea()
        scroll.setWidgetResizable(True)
        body = QtWidgets.QWidget()
        rows = QtWidgets.QVBoxLayout(body)
        for label, value in details(s):
            line = QtWidgets.QLabel(f"{label} · {value}" if value else label)
            line.setTextFormat(QtCore.Qt.TextFormat.PlainText)
            line.setWordWrap(True)
            line.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
            rows.addWidget(line)
        rows.addStretch()
        scroll.setWidget(body)
        layout.addWidget(scroll)
        if s.interface == "ATA":
            layout.addWidget(QtWidgets.QLabel(tr("ATA attributes")))
            self.table = table = QtWidgets.QTableWidget(len(s.ata_attributes), 7)
            table.setHorizontalHeaderLabels(["ID", tr("Name"), tr("Normalized"), tr("Worst"),
                                             tr("Threshold"), tr("Interpreted"), tr("Flags")])
            table.verticalHeader().hide()
            table.setEditTriggers(QtWidgets.QAbstractItemView.EditTrigger.NoEditTriggers)
            table.setHorizontalScrollMode(QtWidgets.QAbstractItemView.ScrollMode.ScrollPerPixel)
            for i, attr in enumerate(s.ata_attributes):
                for j, text in enumerate(ata_row(attr)):
                    table.setItem(i, j, QtWidgets.QTableWidgetItem(text))
            table.resizeColumnsToContents()
            layout.addWidget(table, 2)
        close = QtWidgets.QPushButton(tr("Close"))
        close.clicked.connect(self.close)
        layout.addWidget(close)

    def refresh(self, s, failed):
        state, age = freshness(s, failed)
        self.age.setText(" · ".join(filter(None, ("UDisks2", tr("Source age"), age, state))))
