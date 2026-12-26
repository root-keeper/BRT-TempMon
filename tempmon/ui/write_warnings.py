"""Presentation and explicit configuration of passive block-write warnings."""
import re
from dataclasses import asdict

from tempmon.i18n import tr
from tempmon.qt_compat import QtCore, QtWidgets
from tempmon.settings import resolve_limits
from tempmon.write_detector import PROFILES, NS


def decimal(value):
    return f"{value:.6g}".replace(".", tr("."))


def rate(value):
    return "—" if value is None else tr("{0} MiB/s", decimal(value))


def badge(v, stale):
    if stale or v.uncertain:
        return tr("Insufficient data")
    if v.sustained:
        return tr("Sustained writes")
    if v.burst:
        return tr("Write burst")
    return tr("Learning") if v.baseline is None else ""


def details(v, stale):
    reasons = []
    if v.burst:
        reasons.append(tr("Write burst"))
    if v.sustained:
        reasons.append(tr("Sustained writes"))
    status = tr("Observing")
    if v.episode:
        status = tr("Recovering") if v.recovering else tr("Active episode")
    if stale or v.uncertain:
        status = tr("Episode unconfirmed") if v.episode else tr("Insufficient data")
    base = tr("Learning") if v.baseline is None else rate(v.baseline)
    return "\n".join([
        " · ".join([status] + reasons),
        tr("30 s average {0} · threshold {1}", rate(v.fast_rate), rate(v.thresholds[0])),
        tr("Last minute {0} · threshold {1}", rate(v.minute_rate), rate(v.thresholds[1])),
        tr("{0} of {1} min ≥ threshold · trigger 8/10", v.elevated, v.minutes),
        tr("Coverage {0}/30 s · {1}/10 min", decimal(v.fast_ns / NS), v.minutes),
        tr("Baseline {0} · {1}/60 eligible min", base, v.learned),
        tr("Thresholds fixed for this episode") if v.episode else
        (tr("Absolute thresholds") if v.baseline is None else tr("Higher of minimum and scaled baseline")),
    ])


def message(disk):
    v = disk.writes
    if v.sustained:
        line = tr("{0}/10 min ≥ {1}. Last minute {2}.", v.elevated,
                  rate(v.thresholds[1]), rate(v.minute_rate))
    else:
        line = tr("30 s average {0} · threshold {1}", rate(v.fast_rate), rate(v.thresholds[0]))
    return f"{disk.model} · {disk.disk_id}\n{line}"


def parse_value(text):
    text = text.strip().replace(QtCore.QLocale.system().decimalPoint(), ".").replace(",", ".")
    if len(text) > 24 or not re.fullmatch(r"[0-9]+(?:\.[0-9]{1,6})?", text):
        raise ValueError
    return float(text)


class WriteDialog(QtWidgets.QDialog):
    def __init__(self, parent, settings, overrides=None):
        super().__init__(parent)
        self.setWindowTitle(tr("Drive write warnings"))
        self.setMinimumWidth(340)
        layout = QtWidgets.QVBoxLayout(self)
        self.inherited = settings.effective_limits()
        self.profile = None
        form = QtWidgets.QFormLayout()
        layout.addLayout(form)
        if overrides is None:
            self.mode = QtWidgets.QComboBox()
            self.mode.addItem(tr("Off"), "off")
            self.mode.addItem(tr("Card only"), "card")
            self.mode.addItem(tr("Card and system alerts"), "alerts")
            self.mode.setCurrentIndex(self.mode.findData(settings.write_mode))
            form.addRow(tr("Mode"), self.mode)
            self.profile = QtWidgets.QComboBox()
            self.profile.addItem(tr("Low"), "low")
            self.profile.addItem(tr("Normal"), "normal")
            self.profile.addItem(tr("High"), "high")
            self.profile.setCurrentIndex(self.profile.findData(settings.write_profile))
            form.addRow(tr("Sensitivity"), self.profile)
            overrides = settings.write_limits
            hint = tr("System alerts require global alerts and may remain in desktop history.")
        else:
            hint = tr("This drive only, until removal or exit. Empty fields use global settings.")
        explanation = QtWidgets.QLabel(hint + "\n" + tr(
            "Experimental thresholds. While learning, only the minimum applies. Then use the higher of the minimum and factor × baseline."))
        explanation.setWordWrap(True)
        layout.addWidget(explanation)
        group = QtWidgets.QGroupBox(tr("Advanced thresholds"))
        layout.addWidget(group)
        grid = QtWidgets.QGridLayout(group)
        grid.addWidget(QtWidgets.QLabel(tr("Min MiB/s")), 0, 1)
        grid.addWidget(QtWidgets.QLabel(tr("Factor")), 0, 2)
        grid.addWidget(QtWidgets.QLabel(tr("30 s")), 1, 0)
        grid.addWidget(QtWidgets.QLabel(tr("1 min")), 2, 0)
        self.fields = {}
        for i, key in enumerate(asdict(self.inherited)):
            edit = self.fields[key] = QtWidgets.QLineEdit()
            if key in overrides:
                edit.setText(f"{overrides[key]:.6f}".rstrip("0").rstrip(".").replace(".", tr(".")))
            grid.addWidget(edit, i//2+1, i%2+1)
        restore = QtWidgets.QPushButton(tr("Restore profile") if self.profile else tr("Use global settings"))
        restore.clicked.connect(self.restore)
        layout.addWidget(restore)
        self.refresh()
        if self.profile:
            self.profile.currentIndexChanged.connect(self.refresh)
        self.error = QtWidgets.QLabel()
        self.error.setWordWrap(True)
        layout.addWidget(self.error)
        buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Ok |
                                             QtWidgets.QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QtWidgets.QDialogButtonBox.StandardButton.Cancel).setText(tr("Cancel"))
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def restore(self):
        for edit in self.fields.values():
            edit.clear()

    def refresh(self):
        if self.profile:
            self.inherited = PROFILES[self.profile.currentData()]
        for key, value in asdict(self.inherited).items():
            self.fields[key].setPlaceholderText(decimal(value))

    def accept(self):
        try:
            values = {k: parse_value(e.text()) for k, e in self.fields.items() if e.text().strip()}
            resolve_limits(self.inherited, values)
        except ValueError:
            self.error.setText(tr("Enter a minimum of 0.001 or more and a factor of at least 1. Maximum 1,000,000."))
            return
        self.values = values
        super().accept()
