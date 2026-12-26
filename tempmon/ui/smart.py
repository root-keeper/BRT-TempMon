"""Presentation of the last manual UDisks2 reading."""
import time

from tempmon.i18n import tr
from tempmon.models import AtaAttribute, DiskSmartSnapshot
from tempmon.qt_compat import QtCore, QtWidgets, Signal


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


def duration(seconds):
    if seconds >= 86400:
        return tr("{0} d {1} h", seconds // 86400, seconds // 3600 % 24)
    if seconds >= 3600:
        return tr("{0} h {1} min", seconds // 3600, seconds // 60 % 60)
    if seconds >= 60:
        return tr("{0} min {1} s", seconds // 60, seconds % 60)
    return tr("{0} s", seconds)


def freshness(s, failed):
    now = int(time.time())
    age = now - s.updated if s.updated else -1
    stale = failed or s.source_changed or age >= 3600 or now - s.received >= 3600
    return (tr("Stale") if stale else "", duration(age) if age >= 0 else tr("Unknown"))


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
            # Integer millikelvin, preserve sub-centikelvin resolution.
            delta = a.pretty - 273150
            whole, fraction = divmod(abs(delta), 1000)
            pretty = ("-" if delta < 0 else "") + f"{whole}.{fraction:03d} °C"
    return (number(a.id), a.name or tr("Unknown"), number(a.value), number(a.worst),
            number(a.threshold), pretty, f"0x{a.flags:04X}" if a.flags is not None else tr("N/A"))


def yes_no(value):
    if value is None:
        return tr("N/A")
    return tr("Yes") if value else tr("No")


def warning_text(codes):
    if codes is None:
        return tr("N/A")
    if not codes:
        return tr("No warnings reported")
    known = {
        "spare": tr("Spare below threshold"),
        "temperature": tr("Temperature outside limits"),
        "degraded": tr("Reliability degraded"),
        "readonly": tr("Read-only mode"),
        "volatile_mem": tr("Memory backup failure"),
        "pmr_readonly": tr("Persistent memory read-only or unreliable"),
    }
    return "\n".join(known.get(c, tr("Unknown code: {0}", c)) for c in codes)


def comparisons(s):
    if s.source_changed or s.cache_empty:
        return
    if (s.avail_spare is not None and s.spare_thresh is not None
            and 0 <= s.avail_spare < s.spare_thresh <= 100):
        yield tr("Spare below threshold")
    w, c = s.warn_composite_temp_thresh, s.crit_composite_temp_thresh
    t = s.composite_kelvin
    if w and c and w >= c:
        yield tr("Invalid temperature thresholds")
    elif t and c and t >= c:
        yield tr("Composite at or above critical threshold")
    elif t and w and t >= w:
        yield tr("Composite at or above warning threshold")


def summary(s, failed):
    state, age = freshness(s, failed)
    items = ["SMART", tr("Source age"), age, state]
    if s.partial or s.truncated:
        items.append(tr("Partial data"))
    if s.interface == "NVMe":
        items.extend((tr("Available spare") + " " + number(s.avail_spare, "%"),
                      tr("Endurance used") + " " + number(s.percent_used, "%")))
    return " · ".join(filter(None, items))


def details(s: DiskSmartSnapshot):
    yield tr("Status"), None
    if s.partial:
        yield tr("Partial data"), ""
    if s.cache_empty:
        yield tr("Source cache empty"), ""
    if s.source_changed:
        yield tr("Source changed during read"), ""
    if s.truncated:
        yield tr("Truncated"), ""
    if s.interface == "NVMe":
        yield tr("Critical Warning"), warning_text(s.warnings)
        for notice in comparisons(s):
            yield notice, ""
    else:
        yield tr("SMART supported"), yes_no(s.supported)
        yield tr("SMART enabled"), yes_no(s.enabled)
        yield tr("ATA SmartFailing"), yes_no(s.failing)
    yield tr("Received"), timestamp(s.received)
    yield tr("Source updated"), timestamp(s.updated)
    hours = tr("Unknown")
    if s.powered_seconds is not None:
        whole, seconds = divmod(s.powered_seconds, 3600)
        hours = tr("{0} h", whole) if not seconds else tr("{0} h {1} min", whole, seconds // 60)
        if 0 < s.powered_seconds < 60:
            hours = duration(s.powered_seconds)
    yield tr("Power-on time"), hours
    if s.interface == "NVMe":
        yield tr("Controller busy"), number(s.ctrl_busy_minutes, tr(" min"))
        yield tr("Power cycles"), number(s.power_cycles)
        yield tr("Endurance"), None
        yield tr("Endurance used (vendor estimate)"), number(s.percent_used, "%")
        yield tr("Available spare"), number(s.avail_spare, "%")
        yield tr("Spare threshold"), number(s.spare_thresh, "%")
        yield tr("Temperature"), None
        yield "Composite", temperature(s.composite_kelvin)
        yield tr("Composite warning threshold"), temperature(s.warn_composite_temp_thresh)
        yield tr("Composite critical threshold"), temperature(s.crit_composite_temp_thresh)
        yield tr("Warning time"), number(s.warn_composite_temp_time, tr(" min"))
        yield tr("Critical time"), number(s.crit_composite_temp_time, tr(" min"))
        for index, k in enumerate(s.sensors, 1):
            label = tr("Sensor {0}", index) if s.sensors_indexed else tr("Sensor (index unknown)")
            yield label, temperature(k)
        yield tr("Controller totals"), None
        yield tr("SMART Host Reads"), number(s.total_read_bytes, tr(" bytes"))
        yield tr("SMART Host Writes"), number(s.total_written_bytes, tr(" bytes"))
        yield tr("Errors"), None
        yield tr("Media errors"), number(s.media_errors)
        yield tr("Error log entries"), number(s.num_err_log_entries)
        yield tr("Unsafe shutdowns"), number(s.unsafe_shutdowns)
    else:
        yield tr("Errors"), None
        yield tr("Bad sectors"), number(s.bad_sectors)
        yield tr("Attributes failing now"), number(s.attributes_failing)
        yield tr("Attributes failed in the past"), number(s.attributes_failed_in_the_past)
    yield tr("Self-test"), None
    status = tr(s.test_result) if s.test_result else tr("N/A")
    if s.test_result == "Success":
        status = tr("No errors or never run")
    if s.unknown_status:
        status = tr("Unknown code: {0}", s.unknown_status)
    yield tr("Last SMART self-test: {0}", status), ""
    if s.test_result == "InProgress":
        yield tr("Remaining"), number(s.test_remaining, "%")


class SmartDialog(QtWidgets.QDialog):
    reread = Signal(str)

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
        body.setObjectName("scrollContent")
        rows = QtWidgets.QVBoxLayout(body)
        alerts = set(comparisons(s))
        if s.warnings:
            alerts.add(tr("Critical Warning"))
        if s.failing:
            alerts.add(tr("ATA SmartFailing"))
        for label, value in details(s):
            line = QtWidgets.QLabel(f"{label} · {value}" if value else label)
            style = "smartAlert" if label in alerts else "val"
            line.setObjectName("sec" if value is None else style)
            line.setTextFormat(QtCore.Qt.TextFormat.PlainText)
            line.setWordWrap(True)
            line.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
            rows.addWidget(line)
        rows.addStretch()
        scroll.setWidget(body)
        layout.addWidget(scroll, 1)
        if s.interface == "ATA":
            title = tr("ATA attributes")
            if not s.ata_attributes:
                title += " · " + (tr("None") if s.attributes_available else tr("N/A"))
            heading = QtWidgets.QLabel(title)
            heading.setObjectName("sec")
            layout.addWidget(heading)
        if s.ata_attributes:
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
            table.verticalHeader().setDefaultSectionSize(24)
            table.setMinimumHeight(155)
            layout.addWidget(table, 1)
        close = QtWidgets.QPushButton(tr("Close"))
        close.clicked.connect(self.close)
        buttons = QtWidgets.QHBoxLayout()
        self.read = QtWidgets.QPushButton(tr("Read again"))
        self.read.clicked.connect(self._read_again)
        buttons.addWidget(self.read)
        buttons.addWidget(close)
        layout.addLayout(buttons)

    def _read_again(self):
        self.close()
        self.reread.emit(self.data.disk_id)

    def refresh(self, s, failed):
        state, age = freshness(s, failed)
        elapsed = max(0, int(time.time()) - s.received)
        items = ("UDisks2", tr("Source age"), age, tr("Received {0} ago", duration(elapsed)), state,
                 tr("Previous reading") if failed else "")
        self.age.setText(" · ".join(filter(None, items)))
        style = "smartAlert" if state else "val"
        if self.age.objectName() != style:
            self.age.setObjectName(style)
            self.age.style().unpolish(self.age)
            self.age.style().polish(self.age)
