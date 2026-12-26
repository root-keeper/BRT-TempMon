import copy
from dataclasses import replace
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from tempmon import i18n
from tempmon.diagnostics import export_json
from tempmon.disk_stats import Accumulator, Sample
from tempmon.engine import TelemetryHistory
from tempmon.models import (AtaAttribute, CpuSnapshot, DiskSmartSnapshot, DiskSnapshot,
                            MemorySnapshot, SystemSnapshot)
from tempmon.qt_compat import QtCore, QtWidgets
from tempmon.settings import TempMonSettings
from tempmon.smart import SmartCache
from tempmon.ui.export import save_atomic
from tempmon.ui.main_window import TempMonMainWindow
from tempmon.write_detector import Detector, Limits, NS, MIB

NOW = 1798243200
BIG = 2**63 + 13
KEY = ("boot-private", 123456789, "private-dev")
SECRET = ("SN-987654321 WWN-X 98d42cc7-b142-4f2c-aa72-e61538570280 /home/alice "
          "host-secret 192.0.2.1 00:11:22:33:44:55 SSID-X token-secret password-X")


def fixture(n=2, ata_rows=3, all_ata=False):
    disks = []
    cache = SmartCache()
    settings = TempMonSettings(write_mode="card")
    for i in range(n):
        key = (KEY[0], KEY[1] + i, KEY[2] + str(i))
        acc = Accumulator(key)
        acc.add(Sample(NS, NS, BIG, 0, 0), 1000)
        acc.add(Sample(2*NS, 2*NS, BIG, 0, 0), 1000)
        acc.interrupt()
        acc.add(Sample(5*NS, 5*NS, BIG, 42, 0), 1000)
        interface = "ATA" if i or all_ata else "NVMe"
        disk = DiskSnapshot(f"private-name{i}", model=("Samsung SSD 870 EVO 1TB" if interface == "ATA"
                                                else "Samsung SSD 980 PRO 1TB"),
                            kind="SSD", capacity_bytes=10**12, smart_interface=interface,
                            generation=(*key, "private-backend"), temp_c=0,
                            statistics=acc.view(), writes=Detector(key).view())
        disks.append(disk)
    cache.sync(disks, False)
    for d in disks:
        s = DiskSmartSnapshot(d.disk_id, d.smart_interface, received=NOW-1, updated=NOW-10,
                              partial=False, powered_seconds=0)
        if s.interface == "ATA":
            s.attributes_available = True
            s.ata_attributes = [AtaAttribute(i % 255 + 1, SECRET, 31, 100, -1, 0, BIG, 1)
                                for i in range(ata_rows)]
        else:
            s.sensors = (300, 0)
            s.total_written_bytes = BIG
            s.warnings = ("spare", SECRET)
            s.partial = True
        cache.accept(cache.begin(d.disk_id), s)
    return SystemSnapshot(100, CpuSnapshot(), [], MemorySnapshot(), disks), cache, settings


def encode(snap, cache, settings, overrides=None, **kw):
    return export_json(snap, cache, settings, overrides or {}, now=NOW, monotonic=101,
                       offline=kw.pop("offline", False), **kw)


class SchemaTests(unittest.TestCase):
    def setUp(self):
        self.snap, self.cache, self.settings = fixture()
        self.a, self.b = self.snap.disks

    def rows(self, **kw):
        return json.loads(encode(self.snap, self.cache, self.settings, **kw))["disks"]

    def test_documented_example(self):
        path = Path(__file__).resolve().parents[1] / "docs" / "storage-example.json"
        self.assertEqual(json.loads(path.read_bytes()), json.loads(encode(*fixture())))

    def test_scopes_and_precision(self):
        a, b = self.rows()
        self.assertEqual([a["id"], b["id"]], ["disk_1", "disk_2"])
        self.assertEqual(self.rows(selected=self.b), [dict(b, id="disk_1")])
        self.assertEqual(a["model"], self.a.model)
        self.assertEqual(a["temperature_c"], 0)
        io = a["block_io"]
        self.assertEqual(io["read"]["kernel_bytes"], str(BIG))
        self.assertEqual(io["write"]["session_bytes"], 42)
        self.assertEqual((io["gaps"], io["covered_ns"], io["busy_average_pct"]), (1, NS, 0))
        self.assertEqual(a["smart"]["host_write_bytes"], str(BIG))
        self.assertTrue(a["smart"]["partial"])
        self.assertEqual(a["smart"]["sensors_k"], [300, None])
        self.assertEqual(b["smart"]["powered_seconds"], 0)
        self.assertIsNone(b["smart"]["attributes"][0]["worst"])
        self.snap.disks.clear()
        self.assertEqual(self.rows(), [])
        with self.assertRaises(ValueError):
            self.rows(selected=self.b)
        self.assertEqual(json.loads(encode(None, self.cache, self.settings))["state"], "unavailable")

    def test_whitelist_and_strict_numbers(self):
        self.snap.cpu.name = self.snap.magpie_error = SECRET
        self.a.model = "Samsung SSD 980 PRO 1TB " + SECRET
        self.a.kind = self.a.smart_interface = self.a.serial_number = SECRET
        self.b.model = self.b.serial_number = SECRET
        self.a.extra_temps_c = {SECRET: 0}
        self.a.temp_c = float("nan")
        self.b.temp_c = float("-inf")
        self.a.statistics = replace(self.a.statistics, reason=SECRET, busy_max=float("inf"))
        for s in self.cache.last.values():
            s.unknown_status = s.test_result = SECRET
            s.failing = s.percent_used = {"token": SECRET}
            s.extra = {"uuid": SECRET, "nested": [SECRET]}
        data = encode(self.snap, self.cache, self.settings).decode()
        for value in SECRET.split() + ["private", "123456789", "NaN", "Infinity"]:
            self.assertNotIn(value, data)
        a, b = json.loads(data, parse_constant=self.fail)["disks"]
        self.assertEqual(a["smart"]["warnings"], ["spare", "unknown"])
        self.assertIsNone(b["model"])
        self.assertEqual(set(b["smart"]["attributes"][0]),
                         {"id", "flags", "value", "worst", "threshold"})

    def test_freshness_and_generation(self):
        s = self.cache.last[self.a.disk_id]
        s.updated = None
        self.assertEqual(self.rows()[0]["smart"]["state"], "unknown")
        s.updated = NOW - 3600
        self.assertEqual(self.rows()[0]["smart"]["state"], "stale")
        self.assertEqual(self.rows(offline=True)[1]["block_io"]["state"], "stale")
        self.a.generation = ("replacement",)
        self.assertEqual(self.rows()[0]["smart"], {"state": "unavailable"})
        self.cache.sync(self.snap.disks, False)
        self.assertEqual(self.rows()[0]["smart"], {"state": "missing"})
        self.cache.accept(self.cache.begin(self.a.disk_id), None)
        self.assertEqual(self.rows()[0]["smart"], {"state": "unavailable"})

    def test_no_io_or_requests(self):
        args = fixture(3, 256, True)
        with patch("builtins.open") as files, patch("os.open") as fds, \
                patch("os.scandir") as scan, patch("subprocess.Popen") as process, \
                patch("tempmon.magpie_client.MagpieClient._send_request") as ipc, \
                patch("tempmon.magpie_client.MagpieClient.get_disk_smart") as smart, \
                patch("tempmon.collectors.disk_extra.DiskExtraCollector.collect") as extra, \
                patch("tempmon.engine.TelemetryWorker._poll_once") as poll:
            rows = json.loads(encode(*args))["disks"]
            self.assertEqual([len(d["smart"]["attributes"]) for d in rows], [256]*3)
            for call in (files, fds, scan, process, ipc, smart, extra, poll):
                call.assert_not_called()

    def test_detector_and_purity(self):
        self.settings.write_mode = "off"
        self.assertEqual(self.rows()[0]["write_detector"]["state"], "disabled")
        self.settings.write_mode = "alerts"
        self.assertTrue(self.rows()[0]["write_detector"]["learning"])
        key = self.a.statistics.key
        det = Detector(key, Limits(5, 2, 8, 4))
        for i in range(1, 33):
            self.a.writes = det.add(i*NS, NS, 10*MIB)
        before = copy.deepcopy((self.snap, self.cache.__dict__, self.settings))
        overrides = {key: {"burst": 5, "burst_factor": 2}}
        v = self.rows(overrides=overrides)[0]["write_detector"]
        self.assertEqual((v["episode"], v["reasons"], v["burst_threshold_mib_per_s"],
                          v["burst_factor"]), ("active", ["burst"], 5, 2))
        self.assertEqual(before, (self.snap, self.cache.__dict__, self.settings))
        self.assertEqual(self.rows()[0]["write_detector"]["state"], "unavailable")


class SaveTests(unittest.TestCase):
    def test_atomic(self):
        with tempfile.TemporaryDirectory() as root:
            p = Path(root) / "export.json"
            save_atomic(p, b"old", self.fail)
            self.assertEqual(p.stat().st_mode & 0o777, 0o600)
            self.assertFalse(save_atomic(p, b"new", lambda: False))
            for call in ("fsync", "replace"):
                with patch("os." + call, side_effect=OSError), self.assertRaises(OSError):
                    save_atomic(p, b"new", lambda: True)
                self.assertEqual(list(p.parent.iterdir()), [p])
                self.assertEqual(p.read_bytes(), b"old")
            link = p.with_suffix(".link")
            link.symlink_to(p)
            with self.assertRaises(OSError):
                save_atomic(link, b"new", self.fail)
            self.assertEqual(p.read_bytes(), b"old")
            save_atomic(p, b"new", lambda: True)
            self.assertEqual(p.read_bytes(), b"new")


class MenuTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    def setUp(self):
        with patch.object(TempMonMainWindow, "_init_worker"):
            w = self.w = TempMonMainWindow()
        self.addCleanup(w.deleteLater)
        self.addCleanup(w.tray.hide)
        self.addCleanup(i18n.set_language, "en", "C")
        w._worker = Mock(history=TelemetryHistory())
        w._last_good, w.smart, w.settings = fixture()
        self.requests = []
        w._req_smart.connect(self.requests.append)
        w.resize(400, 620)

    def test_languages_themes_and_cancel(self):
        w = self.w
        original = encode(w._last_good, w.smart, w.settings)
        box = QtWidgets.QMessageBox
        with patch.object(box, "exec", return_value=box.StandardButton.Save), \
                patch.object(QtWidgets.QFileDialog, "getSaveFileName", return_value=("", "")) as dialog, \
                patch("tempmon.ui.export.save_atomic") as save:
            for lang in ("ru", "en"):
                for theme in ("auto", "dark", "light"):
                    w.settings.language, w.settings.theme_mode = lang, theme
                    w._retranslate()
                    w._apply_theme()
                    w.export_menu.aboutToShow.emit()
                    self.assertEqual(w.width(), 400)
                    self.assertEqual(w.export_menu.title(), i18n.tr("De-identified diagnostic export"))
                    self.assertEqual(original, encode(w._last_good, w.smart, w.settings))
                    w.export_menu.actions()[0].trigger()
            self.assertEqual(dialog.call_count, 6)
            self.assertRegex(dialog.call_args.args[2], r"^tempmon-\d{8}-\d{6}Z.json$")
            save.assert_not_called()
        self.assertFalse(self.requests or self.w._worker.mock_calls)

    def test_preview_cancel_and_passive_menu(self):
        w = self.w
        seen = []

        def cancel():
            dialog = self.app.activeModalWidget()
            seen.append(dialog.detailedText())
            dialog.reject()

        with patch("tempmon.ui.export.save_atomic") as save, \
                patch.object(QtWidgets.QFileDialog, "getSaveFileName") as choose, \
                patch("tempmon.ui.export.export_json", wraps=export_json) as build:
            w.export_menu.aboutToShow.emit()
            build.assert_not_called()
            QtCore.QTimer.singleShot(0, cancel)
            w.export_menu.actions()[0].trigger()
            self.assertEqual(len(json.loads(seen[0])["disks"]), 2)
            choose.assert_not_called()
            save.assert_not_called()

    def test_menu_replacement_and_overwrite_consent(self):
        w = self.w
        box = QtWidgets.QMessageBox
        w.export_menu.aboutToShow.emit()
        action = w.export_menu.actions()[-1]
        w._last_good.disks[-1].generation = ("new",)
        w.smart.sync(w._last_good.disks, False)
        with patch.object(box, "warning") as warn, patch.object(box, "exec") as preview:
            action.trigger()
            warn.assert_called_once()
            preview.assert_not_called()
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "existing.json"
            path.write_bytes(b"old")
            with patch.object(box, "question", side_effect=[box.StandardButton.No, box.StandardButton.Yes]), \
                    patch.object(box, "information") as success, \
                    patch.object(box, "exec", return_value=box.StandardButton.Save), \
                    patch.object(QtWidgets.QFileDialog, "getSaveFileName", return_value=(str(path), "")):
                w.export_menu.actions()[0].trigger()
                self.assertEqual(path.read_bytes(), b"old")
                w.export_menu.actions()[0].trigger()
                self.assertEqual(len(json.loads(path.read_bytes())["disks"]), 2)
                success.assert_called_once()

    def test_selection_and_save(self):
        w = self.w
        box = QtWidgets.QMessageBox
        w.export_menu.aboutToShow.emit()
        action = w.export_menu.actions()[-1]
        with tempfile.TemporaryDirectory() as root, patch.object(box, "warning") as warn, \
                patch.object(box, "information") as success, \
                patch.object(box, "exec", return_value=box.StandardButton.Save), \
                patch.object(QtWidgets.QFileDialog, "getSaveFileName") as dialog:
            path = Path(root) / "saved.json"
            dialog.return_value = (str(path), "")
            with patch("os.fsync", side_effect=OSError):
                action.trigger()
            warn.assert_called_once()
            self.assertFalse(path.exists())
            def disappear(*args, **kw):
                w._last_good.disks.clear()
                w.smart.sync([], False)
                return str(path), ""
            dialog.side_effect = disappear
            action.trigger()
            success.assert_called_once()
            rows = json.loads(path.read_bytes())["disks"]
            self.assertEqual([r["smart"]["interface"] for r in rows], ["ATA"])
            action.trigger()
            self.assertEqual(warn.call_count, 2)
            w.export_menu.aboutToShow.emit()
            self.assertFalse(w.export_menu.actions()[0].isEnabled())
        self.assertFalse(self.requests or w._worker.mock_calls)
