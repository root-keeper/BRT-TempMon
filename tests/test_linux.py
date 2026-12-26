"""Run with python3 -m unittest discover -s tests. No hardware or backend needed."""

import ast
import json
import os
from pathlib import Path
from string import Formatter
import tempfile
import unittest
from unittest.mock import Mock, patch

os.environ["QT_QPA_PLATFORM"] = "offscreen"

from tempmon import i18n
from tempmon.collectors import cpu_extra, disk_extra, gpu_xe_extra
from tempmon.engine import TelemetryWorker
from tempmon.magpie_client import MagpieError
from tempmon.models import CpuSnapshot, GpuSnapshot, MemorySnapshot, SystemSnapshot
from tempmon.proto import cpu_pb2, disks_pb2, fan_pb2, gpus_pb2, memory_pb2
from tempmon.qt_compat import QtCore, QtWidgets
from tempmon.settings import TempMonSettings, config_file_path
from tempmon.smart import Request
from tempmon.ui.smart import details, ata_row
from tempmon.models import DiskSnapshot
from tempmon.ui.main_window import TempMonMainWindow
from tempmon.ui.tray import make_tray_icon


def wire(cls, **values):
    msg = cls(**values)
    for field in msg.FindInitializationErrors():
        setattr(msg, field, msg.DESCRIPTOR.fields_by_name[field].default_value)
    return cls.FromString(msg.SerializeToString())


class LinuxTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        env = patch.dict(os.environ, {k: cls.tmp.name for k in (
            "XDG_CONFIG_HOME", "XDG_RUNTIME_DIR", "XDG_CACHE_HOME", "XDG_DATA_HOME")})
        env.start()
        cls.addClassCleanup(env.stop)
        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    def setUp(self):
        i18n.set_language("en", "ru_RU")
        TempMonSettings(language="en").save()

    def test_numeric_preferences(self):
        target = config_file_path()
        for value in ('NaN', 'Infinity', '-Infinity', '1e500', '1e-500', 'false', '49', '111'):
            with self.subTest(value=value):
                target.write_text('{"theme_mode":"dark","cpu_crit_temp":' + value + ',"update_interval_ms":true}')
                settings = TempMonSettings.load()
                self.assertEqual(settings.cpu_crit_temp, 85)
                self.assertEqual(settings.update_interval_ms, 1000)
                self.assertEqual(settings.theme_mode, 'dark')
        for raw in ('[]', '{"language":"ru"}' + ' ' * 1_100_000):
            target.write_text(raw)
            self.assertEqual(TempMonSettings.load(), TempMonSettings())

    def test_fractional_preferences(self):
        from tempmon.ui.settings_dialog import SettingsDialog
        s = TempMonSettings(cpu_crit_temp=85.5, gpu_crit_temp=90.123456, ram_crit_pct=90.7)
        dlg = SettingsDialog(s, False)
        dlg.cmb_language.setCurrentIndex(dlg.cmb_language.findData('ru'))
        dlg.apply_to(s)
        self.assertEqual((s.cpu_crit_temp, s.gpu_crit_temp, s.ram_crit_pct), (85.5, 90.123456, 90.7))
        dlg.deleteLater()

    def test_atomic_preferences(self):
        target = config_file_path()
        before = target.read_bytes()
        for fault in (patch('os.write', return_value=1), patch('os.replace', side_effect=PermissionError())):
            with fault, self.assertRaises(OSError):
                TempMonSettings(language='ru').save()
            self.assertEqual(target.read_bytes(), before)
            self.assertEqual(list(target.parent.iterdir()), [target])
        self.assertEqual(target.stat().st_mode & 0o777, 0o600)
        with self.assertRaises(ValueError):
            TempMonSettings(ram_crit_pct=float('nan')).save()

    def test_settings_failure_preserves_state(self):
        win = self.window_with_mock_worker()
        emitted = []
        win._req_interval.connect(emitted.append)
        win._req_writes.connect(lambda *args: emitted.append(args))
        win.settings.write_mode = 'alerts'
        win._write_overrides['test'] = {}
        original = win.settings
        with patch.object(QtWidgets.QMessageBox, 'warning') as warning, patch.object(
                TempMonSettings, 'save', side_effect=PermissionError()):
            win.cpu_card.set_expanded(True)
            win._on_section_toggled('cpu', True)
            self.assertFalse(win.cpu_card.is_expanded())
            def accept():
                dlg = self.app.activeModalWidget()
                dlg.writes.write_mode = 'off'
                dlg.spin_interval.setValue(2500)
                dlg.accept()
            QtCore.QTimer.singleShot(0, accept)
            win.open_settings()
            self.assertEqual(warning.call_count, 2)
        self.assertIs(win.settings, original)
        self.assertIn('test', win._write_overrides)
        self.assertEqual(win.settings.update_interval_ms, 1000)
        self.assertEqual(emitted, [])

    def test_catalog(self):
        keys = set()
        for path in Path(i18n.__file__).parent.rglob("*.py"):
            if "proto" in path.parts:
                continue
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "tr":
                    if isinstance(node.args[0], ast.Constant):
                        key = node.args[0].value
                        keys.add(key)
                        fields = self.fields(key)
                        self.assertEqual({int(f[0]) for f in fields}, set(range(len(node.args)-1)), key)
        keys.update(("None", "Unknown", "Floppy", "Optical", "Aborted", "Fatal Error",
                     "In Progress", "Compute", "3D+Compute"))
        keys.update(disks_pb2.SmartData.TestResult.keys())
        self.assertEqual(keys, set(i18n._RU))
        for key, translation in i18n._RU.items():
            self.assertNotRegex(key, "[А-Яа-яЁё]")
            self.assertTrue(translation.strip())
            self.assertEqual(self.fields(key), self.fields(translation), key)

    @staticmethod
    def fields(text):
        return sorted((k, s, c) for _, k, s, c in Formatter().parse(text) if k is not None)

    def test_locale_and_upgrade(self):
        for choice, locale, expected in [
            ("system", "ru_RU", "Выход"), ("system", "ru-BY", "Выход"),
            ("system", "de_DE", "Quit"), ("system", "C", "Quit"),
            ("en", "ru_RU", "Quit"), ("ru", "en_US", "Выход")
        ]:
            i18n.set_language(choice, locale)
            self.assertEqual(i18n.tr("Quit"), expected)
        for extra in ({}, {"language": "fr"}, {"language": 7}):
            config_file_path().write_text(json.dumps(dict(theme_mode="dark", expanded_sections={"cpu": True}, **extra)))
            settings = TempMonSettings.load()
            self.assertEqual(settings.language, "system")
            settings.language = "ru"
            settings.save()
            self.assertEqual(TempMonSettings.load(), settings)
            self.assertTrue(settings.expanded_sections["cpu"])
            self.assertEqual(settings.theme_mode, "dark")

    def worker(self):
        with patch.object(cpu_extra.CpuExtraCollector, "_find_cpu_hwmon", return_value=None), \
                patch.object(cpu_extra.glob, "glob", return_value=[]):
            worker = TelemetryWorker()
        worker._client = Mock(pid=123, restart_count=0)
        return worker

    def test_sysfs(self):
        root = Path(self.tmp.name)
        for driver, label in [("coretemp", "Core 0"), ("k10temp", "Tccd1")]:
            hw = root / driver / "hwmon42"
            hw.mkdir(parents=True)
            (hw / "name").write_text(driver)
            (hw / "temp1_label").write_text(label)
            sensor = hw / "temp1_input"
            sensor.write_text("51000")
            with patch.object(cpu_extra, "Path", side_effect=lambda p: hw.parent if p == "/sys/class/hwmon" else Path(p)), patch.object(cpu_extra.glob, "glob", return_value=[]):
                cpu = cpu_extra.CpuExtraCollector()
                self.assertEqual(cpu._read_core_temps(), {label: 51})
                sensor.unlink()
                self.assertEqual(cpu._read_core_temps(), {})
                sensor.write_text("48000")
                self.assertEqual(cpu._read_core_temps(), {label: 48})

    def test_disk_metadata_only_visible_and_hidden(self):
        root = Path(self.tmp.name) / "block"
        queue = root / "sda/queue"
        queue.mkdir(parents=True)
        (queue / "rotational").write_text("1")
        for directory in ("hwmon1", "hwmon/hwmon2"):
            hw = root / "sda/device" / directory
            hw.mkdir(parents=True)
            (hw / "temp1_input").write_text("43000")
        worker, client, frames = self.polling_worker()
        client.get_gpus.return_value = {}
        original = Path.read_text
        reads = []

        def record(path, *args, **kwargs):
            reads.append(path)
            return original(path, *args, **kwargs)

        with patch.object(disk_extra, "Path", return_value=root), patch.object(Path, "read_text", record):
            for visible in (True, False):
                worker.set_view_flags(visible, {}, False, False)
                for raw, expected in ((310150, 37), (273150, 0), (0, None), (None, None)):
                    client.get_disks.return_value = [
                        wire(disks_pb2.Disk, id="sda", temperature_milli_k=raw)]
                    worker._poll_once()
                    disk = frames[-1].disks[0]
                    self.assertTrue(disk.is_rotational)
                    self.assertEqual(disk.temp_c, expected)
        self.assertEqual(reads, [queue / "rotational"] * 8)
        client.get_disk_smart.assert_not_called()

    def test_smart(self):
        worker = self.worker()
        results = []
        worker.smart_ready.connect(lambda *args: results.append(args))
        data = disks_pb2.SmartData(powered_on_seconds=7200, last_update_time=10, test_result=1)
        data.nvme.percent_used = 101
        data.nvme.media_errors = 0
        data.nvme.total_data_written = 4096
        worker._client.get_disk_smart.return_value = data.FromString(data.SerializeToString())
        worker.fetch_disk_smart(Request("nvme7n1", (), 1))
        smart = results[-1][1]
        self.assertIsNone(smart.avail_spare)
        self.assertEqual(smart.media_errors, 0)
        self.assertIn("101%", dict(details(smart)).values())
        i18n.set_language("ru", "C")
        self.assertTrue(any("Прерван" in label for label, _ in details(smart)))
        data.ata.attributes.add(id=197, name="Pending", flags=0, value=99, worst=98,
                                threshold=1, pretty=3, pretty_unit=3)
        worker._client.get_disk_smart.return_value = data.FromString(data.SerializeToString())
        worker.fetch_disk_smart(Request("sda", (), 1))
        text = " ".join(ata_row(results[-1][1].ata_attributes[0]))
        self.assertIn("Pending", text)
        self.assertIn("Секторов: 3", text)
        self.assertTrue(any("самотест" in label for label, _ in details(results[-1][1])))
        data.ata.attributes[0].pretty_unit = 0
        data.ata.attributes[0].pretty = 1234567
        worker._client.get_disk_smart.return_value = data
        worker.fetch_disk_smart(Request("sda", (), 1))
        text = " ".join(ata_row(results[-1][1].ata_attributes[0]))
        self.assertNotIn("1234567", text)
        self.assertIn("н/д", text)

    def switch(self, window, lang, theme, accept=True):
        def choose():
            dialog = self.app.activeModalWidget()
            dialog.cmb_language.setCurrentIndex(dialog.cmb_language.findData(lang))
            dialog.cmb_theme.setCurrentIndex(dialog.cmb_theme.findData(theme))
            dialog.accept() if accept else dialog.reject()
        QtCore.QTimer.singleShot(0, choose)
        window.open_settings()
        self.app.processEvents()

    @patch("tempmon.engine._gpu_hwmon_index", return_value=None)
    def test_live_gui(self, _index):
        w = self.worker()
        with patch.object(TempMonMainWindow, "_init_worker"):
            win = TempMonMainWindow()
        win._worker = w
        self.addCleanup(win.deleteLater)
        self.addCleanup(win.tray.hide)
        win.show()
        self.app.processEvents()
        self.switch(win, "ru", "light", False)
        self.assertEqual(win.btn_settings.text(), "Settings")
        self.switch(win, "ru", "dark")
        self.assertEqual(win.btn_settings.text(), "Настройки")
        self.assertTrue(win._theme.is_dark)
        win.mem_card.btn_toggle.click()
        client = w._client
        client.get_cpu.return_value = wire(cpu_pb2.Cpu, name="Ryzen", temperature_celsius=98)
        client.get_memory.return_value = wire(memory_pb2.Memory, mem_total=100, mem_available=5)
        client.get_fans.return_value = []
        kinds = ["NVMe", "SSD", "HDD", "ThumbDrive", "eMMC", "SD"]
        client.get_disks.return_value = [
            wire(disks_pb2.Disk, id=k, smart_interface=0, kind=getattr(disks_pb2.DiskKind, k)) for k in kinds]
        drivers = {"a": "i915", "b": "xe", "c": "amdgpu", "d": "nvidia", "e": "amdgpu"}
        client.get_gpus.return_value = {
            k: wire(gpus_pb2.Gpu, id=k, vendor_id=v, device_name="Model "+k)
            for k, v in zip(drivers, [0x8086, 0x8086, 0x1002, 0x10de, 0x1002])}
        w._gpu_extra.collect = lambda gid, **kw: gpu_xe_extra.GpuExtraData(driver=drivers[gid])
        w._cpu_extra.collect = lambda **kw: cpu_extra.CpuExtraData()
        w._disk_extra.collect = lambda *a, **kw: disk_extra.DiskExtraData()
        frames = []
        w.snapshot_ready.connect(frames.append)
        w._poll_once()
        with patch.object(win.tray, "showMessage") as notify:
            win._on_snapshot(frames[-1])
            self.assertEqual(notify.call_count, 2)
            self.assertIn("перегрев", notify.call_args_list[0].args[0])
            self.assertEqual(len(win._gpu_cards), 5)
            self.assertIn("н/д", win._gpu_cards["b"].lbl_main.text())
            self.assertIn("Диск", win.tray.toolTip())
            self.assertIn("Отключён", win.mem_card.lbl_extra.text())
            self.assertEqual(len(win.disks_card._rows), 6)
            win.disks_card.btn_toggle.click()
            win._on_snapshot(frames[-1])
            self.assertFalse(win.disks_card._rows["SSD"]["btn_smart"].isHidden())
            win.close()
            self.assertFalse(win.isVisible())
            self.switch(win, "en", "light")
            self.assertEqual(TempMonSettings.load().language, "en")
            self.assertFalse(win._theme.is_dark)
            self.assertIn("Drive", win.tray.toolTip())
            win.act_open.trigger()
            self.assertTrue(win.isVisible())
            self.assertTrue(win.disks_card._rows["SSD"]["btn_smart"].isVisible())
            win.disks_card.btn_toggle.click()
            win._on_snapshot(frames[-1])
            self.assertFalse(win.disks_card._rows["SSD"]["btn_smart"].isVisible())
            self.assertIn("Engines", win._gpu_cards["a"].lbl_engines.text())
            self.assertIn("Disabled", win.mem_card.lbl_extra.text())
            self.assertEqual(notify.call_count, 2)
        client.get_cpu.return_value = wire(cpu_pb2.Cpu, name="Intel")
        client.get_memory.return_value = wire(memory_pb2.Memory, mem_total=100, mem_available=70,
                                              swap_total=20, zram_orig_size=12, zram_compr_size=6)
        for keys in ("ad", "a", "", "ce"):
            client.get_gpus.return_value = {k: wire(gpus_pb2.Gpu, id=k) for k in keys}
            client.get_disks.return_value = [] if not keys else [wire(disks_pb2.Disk, id="sdc")]
            w._poll_once()
            win._on_snapshot(frames[-1])
            self.assertEqual(set(win._gpu_cards), set(keys))
            self.assertEqual(len(win.disks_card._rows), int(bool(keys)))
            self.assertIsNone(frames[-1].cpu.temp_c)
            self.assertIn("compressed", win.mem_card.lbl_extra.text())

    def window_with_mock_worker(self):
        with patch.object(TempMonMainWindow, "_init_worker"):
            win = TempMonMainWindow()
        win._worker = self.worker()
        self.addCleanup(win.deleteLater)
        self.addCleanup(win.tray.hide)
        return win

    @patch("tempmon.ui.main_window.time")
    def test_multi_gpu_alerts(self, clock):
        win = self.window_with_mock_worker()
        clock.monotonic.return_value = 100
        a = GpuSnapshot("a", "Alpha", temp_c=40, utilization_pct=10)
        b = GpuSnapshot("b", "Beta", temp_c=95, utilization_pct=70)
        snap = SystemSnapshot(0, CpuSnapshot(), [a, b], MemorySnapshot(), [])
        with patch.object(win.tray, "showMessage") as notify:
            with patch("tempmon.ui.main_window.make_tray_icon", wraps=make_tray_icon) as icon:
                win._on_snapshot(snap)
                self.assertEqual(icon.call_args.args[1], 95)
            notify.assert_called_once()
            self.assertEqual(notify.call_args.args[:2], ("GPU overheating", "GPU Beta (b): 95°C"))
            self.assertIn("Beta (b): 95°C | 70%", win.act_gpu.text())
            self.assertIn(win.act_gpu.text(), win.tray.toolTip())
            snap.gpus.reverse()
            self.switch(win, "ru", "dark")
            win._on_snapshot(snap)
            notify.assert_called_once()

            clock.monotonic.return_value = 110
            a.temp_c = win.settings.gpu_crit_temp
            win._on_snapshot(snap)
            self.assertEqual(notify.call_count, 2)
            self.assertIn("перегрев", notify.call_args.args[0])
            self.assertIn("Alpha (a)", notify.call_args.args[1])
            snap.gpus = [a]
            win._on_snapshot(snap)
            self.assertIn("Alpha", win.act_gpu.text())
            self.switch(win, "en", "light")
            snap.gpus = [a, b]
            win._on_snapshot(snap)
            self.assertEqual(notify.call_count, 2)

            clock.monotonic.return_value = 100 + win.settings.alert_cooldown_s
            win._on_snapshot(snap)
            self.assertEqual(notify.call_count, 3)
            self.assertIn("Beta", notify.call_args.args[1])
            snap.gpus = [GpuSnapshot("card-c", temp_c=97)]
            win._on_snapshot(snap)
            self.assertEqual(notify.call_args.args[1], "GPU card-c: 97°C")

    @patch("tempmon.engine._gpu_hwmon_index", return_value=None)
    def test_gpu_temperature_recovery(self, _index):
        win = self.window_with_mock_worker()
        w = win._worker
        client = w._client
        client.get_cpu.return_value = wire(cpu_pb2.Cpu)
        client.get_memory.return_value = wire(memory_pb2.Memory)
        client.get_fans.return_value = []
        client.get_disks.return_value = []
        w._cpu_extra.collect = lambda **kw: cpu_extra.CpuExtraData()
        w._gpu_extra.collect = lambda *args, **kw: gpu_xe_extra.GpuExtraData()
        w.snapshot_ready.connect(win._on_snapshot)

        def poll(**temps):
            client.get_gpus.return_value = {
                k: wire(gpus_pb2.Gpu, id=k, device_name="Twin", temperature_c=t)
                for k, t in temps.items()
            }
            w._poll_once()

        with patch.object(win.tray, "showMessage") as notify:
            poll(a=None, b=0)
            self.assertIn("Twin (b): 0°C", win.act_gpu.text())
            poll(a=float("inf"), b=float("nan"))
            self.assertIn("N/A", win.act_gpu.text())
            poll()
            self.assertEqual(win.act_gpu.text(), "GPU: N/A")
            notify.assert_not_called()
            poll(a=92, b=92)
            self.assertEqual(notify.call_count, 2)
            self.assertEqual({call.args[1] for call in notify.call_args_list},
                             {"GPU Twin (a): 92°C", "GPU Twin (b): 92°C"})
            poll(a=None, b=None)
            poll(a=96, b=None)
            self.assertIn("Twin (a): 96°C", win.act_gpu.text())
            self.assertEqual(notify.call_count, 2)

    @patch("tempmon.ui.main_window.time")
    def test_hidden_tray_stale_language_and_recovery(self, clock):
        win = self.window_with_mock_worker()
        self.assertFalse(win.isVisible())
        a = GpuSnapshot("a", "Alpha", temp_c=40)
        b = GpuSnapshot("b", "Beta", temp_c=95)
        live = SystemSnapshot(0, CpuSnapshot(temp_c=52), [a, b], MemorySnapshot(), [])
        failure = SystemSnapshot(0, CpuSnapshot(), [], MemorySnapshot(), [], magpie_error="timeout")
        with patch.object(win.tray, "showMessage") as notify:
            clock.monotonic.return_value = 100
            win._on_snapshot(live)
            notify.assert_called_once()
            self.assertFalse(win.act_telemetry.isVisible())
            self.assertTrue(win.act_gpu.isVisible())
            original = win.tray.toolTip()
            live_icon = win.tray.icon().pixmap(32, 32).toImage()

            clock.monotonic.return_value = 107.9
            win._on_snapshot(failure)
            status = "Connection lost · Stale data (7 s ago)"
            self.assertTrue(win.act_telemetry.isVisible())
            self.assertEqual(win.act_telemetry.text(), status)
            self.assertEqual(win.tray.toolTip(), status + "\n" + original)
            self.assertNotEqual(win.tray.icon().pixmap(32, 32).toImage(), live_icon)

            clock.monotonic.return_value = 112
            self.switch(win, "ru", "light")
            self.assertFalse(win.isVisible())
            self.assertIn("Связь потеряна", win.act_telemetry.text())
            self.assertIn("Данные устарели (12 с назад)", win.tray.toolTip())
            self.assertIn("Beta (b): 95°C", win.act_gpu.text())
            self.assertIn("52°C", win.tray.toolTip())
            clock.monotonic.return_value = 115
            win._on_snapshot(failure)
            self.assertIn("15 с назад", win.act_telemetry.text())

            win._on_snapshot(live)
            self.assertFalse(win.act_telemetry.isVisible())
            self.assertNotIn("устарели", win.tray.toolTip())
            self.assertEqual(win.tray.icon().pixmap(32, 32).toImage(), live_icon)
            notify.assert_called_once()
            self.switch(win, "en", "dark")
            self.assertEqual(win.tray.toolTip(), original)
            clock.monotonic.return_value = 118
            win._on_snapshot(failure)
            self.assertIn("3 s ago", win.tray.toolTip())

    @patch("tempmon.ui.main_window.time")
    def test_stale_readings_never_alert_after_cooldown(self, clock):
        win = self.window_with_mock_worker()
        live = SystemSnapshot(0, CpuSnapshot(temp_c=99), [GpuSnapshot("a", temp_c=99)],
                              MemorySnapshot(), [])
        failure = SystemSnapshot(0, CpuSnapshot(), [], MemorySnapshot(), [], magpie_error="")
        with patch.object(win.tray, "showMessage") as notify:
            clock.monotonic.return_value = 0
            win._on_snapshot(live)
            self.assertEqual(notify.call_count, 2)
            clock.monotonic.return_value = win.settings.alert_cooldown_s + 1
            win._on_snapshot(failure)
            self.assertIn("Stale data", win.tray.toolTip())
            self.switch(win, "ru", "dark")
            win._on_snapshot(failure)
            self.assertEqual(notify.call_count, 2)
            win._on_snapshot(live)
            self.assertEqual(notify.call_count, 4)

    def test_errors_and_tray_menu(self):
        with patch.object(TempMonMainWindow, "_init_worker"):
            win = TempMonMainWindow()
        self.addCleanup(win.deleteLater)
        self.addCleanup(win.tray.hide)
        win._worker = self.worker()
        self.assertEqual(win.tray.toolTip(), "No data")
        self.assertFalse(win.act_cpu.isVisible())
        win._worker._client = None
        frames = []
        win._worker.snapshot_ready.connect(frames.append)
        with patch("tempmon.engine.MagpieClient", side_effect=FileNotFoundError()):
            win._worker._poll_once()
        win._on_snapshot(frames[0])
        self.assertEqual(win.lbl_status.text(), "Magpie not found")
        self.assertEqual(win.tray.toolTip(), "Magpie unavailable · No data")
        self.assertEqual(win.act_telemetry.text(), win.tray.toolTip())
        self.assertFalse(win.act_gpu.isVisible())
        self.switch(win, "ru", "light")
        self.assertIn("не найден", win.lbl_status.text())
        self.assertEqual(win.tray.toolTip(), "Magpie недоступен · Нет данных")
        self.assertEqual(win.act_telemetry.text(), win.tray.toolTip())
        self.assertIn("Соберите", win.lbl_status.toolTip())
        self.assertEqual(win.act_quit.text(), "Выход")
        with patch.object(QtWidgets.QMessageBox, "information") as dialog:
            win.show()
            win.smart.sync([DiskSnapshot("sda")], False)
            win._on_smart_ready(win.smart.begin("sda"), None, "no_data")
            self.assertIn("нет данных", dialog.call_args.args[2])

    def test_backend_restart_spawn_failure(self):
        from tempmon.magpie_client import MagpieClient

        worker = self.worker()
        client = MagpieClient(Path(self.tmp.name) / "missing", Path(self.tmp.name))
        worker._client = client
        frames = []
        worker.snapshot_ready.connect(frames.append)
        worker._poll_once()
        self.assertIsNotNone(frames[-1].magpie_error)
        self.assertIsNone(frames[-1].magpie_pid)
        self.assertEqual(worker.latest_writes, {})

    def test_incomplete_cpu_reply_is_not_zero_load(self):
        from tempmon.magpie_client import MagpieClient
        from tempmon.proto import ipc_pb2

        client = MagpieClient(Path("fake"), Path(self.tmp.name))
        partial = ipc_pb2.Response()
        partial.cpu.cpu.SetInParent()
        complete = ipc_pb2.Response()
        complete.cpu.cpu.CopyFrom(wire(cpu_pb2.Cpu, total_usage_percent=0))
        with patch.object(client, "_ensure_connected_locked") as connect, \
                patch.object(client, "_start_locked"):
            socket = connect.return_value
            for invalid in (partial.SerializePartialToString(), b"\\xff"):
                socket.request.return_value = invalid
                with self.assertRaises(MagpieError):
                    client.get_cpu()
            socket.request.return_value = complete.SerializeToString()
            self.assertEqual(client.get_cpu().total_usage_percent, 0)

    def test_failed_dial_cleanup(self):
        from tempmon.magpie_client import MagpieClient
        from tempmon.nng_ipc import NngError

        failed, connected = Mock(), Mock()
        failed.dial.side_effect = NngError("dial", 1, "not ready")
        with patch("tempmon.magpie_client.subprocess.Popen") as proc, \
                patch("tempmon.magpie_client.NngReqSocket", side_effect=[failed, connected]):
            proc.return_value.poll.return_value = None
            client = MagpieClient(Path("fake"), Path(self.tmp.name))
            client.start()
            failed.close.assert_called_once()
            connected.close.assert_not_called()
            client.stop()
            connected.close.assert_called_once()
            proc.return_value.terminate.assert_called_once()

    def test_close_during_startup(self):
        import threading

        started = threading.Event()
        resume = threading.Event()
        def slow_start(timeout_s):
            started.set()
            resume.wait(2)

        with patch("tempmon.engine.MagpieClient") as factory:
            factory.return_value.start.side_effect = slow_start
            win = TempMonMainWindow()
            win.settings.close_to_tray = False
            win.show()
            is_started = started.wait(2)
            win.close()
            resume.set()
            self.assertTrue(win._thread.wait(3000))
            self.assertTrue(is_started)
            self.assertFalse(win.tray.isVisible())
            factory.return_value.stop.assert_called_once()
            win.deleteLater()
            self.app.processEvents()

    def test_autostart(self):
        from tempmon.ui.main_window import autostart_desktop_path

        with patch.object(TempMonMainWindow, "_init_worker"):
            win = TempMonMainWindow()
        self.addCleanup(win.deleteLater)
        self.addCleanup(win.tray.hide)
        target = autostart_desktop_path()
        for root, command in [
            ("/usr/lib/tempmon", "/usr/bin/tempmon"),
            ("/path with spaces", '/bin/bash "/path with spaces/launch_linux.sh"'),
        ]:
            with patch("tempmon.ui.main_window.app_root_dir", return_value=Path(root)):
                win._set_autostart(True)
                self.assertIn(f"Exec={command} --minimized", target.read_text())
                win._set_autostart(False)
                self.assertFalse(target.exists())

    def test_nonfinite_samples_and_recovery(self):
        w = self.worker()
        client = w._client
        client.get_memory.return_value = wire(memory_pb2.Memory)
        client.get_gpus.return_value = {}
        client.get_fans.return_value = []
        client.get_disks.return_value = []
        w._cpu_extra.collect = lambda **kw: cpu_extra.CpuExtraData()
        frames = []
        w.snapshot_ready.connect(frames.append)
        with patch.object(TempMonMainWindow, "_init_worker"):
            win = TempMonMainWindow()
        self.addCleanup(win.deleteLater)
        self.addCleanup(win.tray.hide)
        win._worker = w
        win.show()
        win.cpu_card.set_expanded(True)
        with patch.object(win.tray, "showMessage") as notify:
            for lang, missing in (("en", "N/A"), ("ru", "н/д")):
                self.switch(win, lang, "light")
                for bad in (float("nan"), float("inf"), float("-inf")):
                    before = list(w.history.cpu_usage)
                    client.get_cpu.return_value = wire(
                        cpu_pb2.Cpu, total_usage_percent=bad, temperature_celsius=bad,
                        core_usage_percent=[bad, 0])
                    w._poll_once()
                    win._on_snapshot(frames[-1])
                    self.assertIsNone(frames[-1].cpu.total_usage_pct)
                    self.assertIsNone(frames[-1].cpu.temp_c)
                    self.assertEqual(list(w.history.cpu_usage), before)
                    self.assertEqual(list(w.history.cpu_temp), [])
                    self.assertIn(missing, win.cpu_card.lbl_main.text())
                    self.assertIn("T0: " + missing, win.cpu_card.lbl_cores_load.text())
                    self.assertLess(win.cpu_card.bar_usage.value(), 0)
                    notify.assert_not_called()
                    client.get_cpu.return_value = wire(cpu_pb2.Cpu, total_usage_percent=42)
                    w._poll_once()
                    win._on_snapshot(frames[-1])
                    self.assertIn("42%", win.cpu_card.lbl_main.text())
                    self.assertEqual(win.cpu_card.bar_usage.value(), 42)
                    self.assertEqual(list(w.history.cpu_usage), before + [42])

    def polling_worker(self, worker=None):
        w = worker or self.worker()
        w._cpu_extra.collect = lambda **kw: cpu_extra.CpuExtraData()
        c = w._client
        c.get_cpu.return_value = wire(cpu_pb2.Cpu)
        c.get_memory.return_value = wire(memory_pb2.Memory, mem_total=100, mem_available=80)
        c.get_disks.return_value = []
        c.get_fans.return_value = []
        c.get_gpus.return_value = {"a": wire(gpus_pb2.Gpu, id="a", temperature_c=40)}
        frames = []
        w.snapshot_ready.connect(frames.append)
        return w, c, frames

    @patch("tempmon.engine._gpu_hwmon_index", side_effect=[None, 3])
    @patch("tempmon.engine.time")
    def test_fan_cache_and_recovery(self, clock, index):
        w, c, frames = self.polling_worker()
        w._gpu_extra.collect = Mock(return_value=gpu_xe_extra.GpuExtraData(driver="xe", fan_rpm=700))
        c.get_fans.side_effect = [
            [], [wire(fan_pb2.Fan, hwmon_index=3, rpm=0, pwm_percent=0)],
            MagpieError("unavailable"), [wire(fan_pb2.Fan, hwmon_index=3, rpm=950)],
        ]
        self.assertIsNone(w._last_fan_attempt)
        for i in range(16):
            clock.monotonic.return_value = i
            w._poll_once()
            self.assertEqual(c.get_fans.call_count, i // 5 + 1)
            self.assertIsNone(frames[-1].magpie_error)
            self.assertEqual(frames[-1].gpus[0].fan_rpm, [700, 0, 700, 950][i // 5])
            if i == 0:
                self.assertEqual(w._cached_fans, [])
            if i == 5:
                self.assertFalse(w._gpu_extra.collect.call_args.kwargs["need_rpm"])
                self.assertFalse(w._gpu_extra.collect.call_args.kwargs["need_pwm"])
            if i == 10:
                self.assertIsNone(w._cached_fans)
                self.assertEqual(w._last_fan_attempt, 10)
        self.assertEqual(index.call_count, 2)

    @patch("tempmon.engine._gpu_hwmon_index", return_value=None)
    def test_independent_gpu_cards_and_fan_error_alert(self, _index):
        win = self.window_with_mock_worker()
        w, c, frames = self.polling_worker(win._worker)
        win._req_view_flags.connect(w.set_view_flags)
        w.snapshot_ready.connect(win._on_snapshot)
        win.settings.expanded_sections["gpu"] = True
        win.settings.show_gpu_processes = True
        win.show()
        w._gpu_extra.collect = Mock(return_value=gpu_xe_extra.GpuExtraData())
        c.get_gpus.return_value["b"] = wire(gpus_pb2.Gpu, id="b", temperature_c=96)
        c.get_fans.side_effect = MagpieError("fans")
        with patch.object(win.tray, "showMessage") as notify:
            w._poll_once()
            notify.assert_called_once()
            self.assertIn("96°C", notify.call_args.args[1])
            self.assertIsNone(frames[-1].magpie_error)
            self.assertEqual(list(w.history.gpu_temp["b"]), [96])
            win._gpu_cards["a"].btn_toggle.click()
            w._poll_once()
            calls = w._gpu_extra.collect.call_args_list[-2:]
            self.assertEqual([(m.args[0], m.kwargs["include_details"]) for m in calls],
                             [("a", False), ("b", True)])
            win._gpu_cards["b"].btn_toggle.click()
            win._gpu_cards["a"].btn_toggle.click()
            w._poll_once()
            self.assertEqual([m.kwargs["include_details"] for m in w._gpu_extra.collect.call_args_list[-2:]],
                             [True, False])
            win.hide()
            w._last_fan_attempt = None
            w._poll_once()
            self.assertEqual(c.get_fans.call_count, 1)
            self.assertEqual(c.get_gpus.call_count, 4)
            self.assertEqual(len(w.history.gpu_temp["b"]), 4)
            for m in w._gpu_extra.collect.call_args_list[-2:]:
                for field in ("include_details", "need_load", "need_clock", "need_gtt"):
                    self.assertFalse(m.kwargs[field])
            notify.assert_called_once()

    @patch("tempmon.engine._gpu_hwmon_index", return_value=None)
    @patch("tempmon.collectors.gpu_xe_extra.time")
    def test_collapsed_xe_summary_and_resume(self, clock, _index):
        w, c, frames = self.polling_worker()
        w.set_view_flags(True, {"a": False}, True, True)
        root = Path(self.tmp.name) / "xe-summary"
        gt = root / "tile0/gt0"
        (gt / "freq0").mkdir(parents=True)
        (gt / "gtidle").mkdir()
        (gt / "freq0/act_freq").write_text("1250")
        clock.monotonic.return_value = 100
        t = gpu_xe_extra._XeDeviceTracker("a", root)
        t.driver, t.drm_dev_dir, t.hwmon_dir = "xe", root, root
        w._gpu_extra._trackers["a"] = t
        t._query_gtt_memory = Mock(return_value=(200, 30))
        fd = root / "fdinfo"
        t._scan_fdinfo_paths = Mock(return_value=[(1, str(fd))])
        mg = c.get_gpus.return_value["a"]
        mg.total_memory, mg.used_memory = 100, 20
        for i, cycles in enumerate([10, 47, 100, 900, 920]):
            clock.monotonic.return_value = 100 + i
            (gt / "gtidle/idle_residency_ms").write_text(str(600 * i))
            (root / "energy1_input").write_text(str(8000000 * i))
            fd.write_text(f"drm-driver: xe\ndrm-client-id: 1\ndrm-pdev: a\n"
                          f"drm-cycles-rcs: {cycles}\ndrm-total-cycles-rcs: {1000 + i * 100}\n")
            if i == 2:
                mg.utilization_percent = 0
                mg.clock_speed_mhz = 900
                mg.total_shared_memory, mg.used_shared_memory = 250, 0
            if i == 3:
                mg.ClearField("utilization_percent")
                mg.ClearField("clock_speed_mhz")
                mg.ClearField("used_shared_memory")
            w._poll_once()
            g = frames[-1].gpus[0]
            self.assertEqual(g.clock_mhz, 900 if i == 2 else 1250)
            self.assertEqual(g.gtt_used_bytes, 0 if i == 2 else 30)
            if i:
                self.assertEqual(g.power_card_w, 8)
            if i == 3:
                self.assertIsNone(g.render_pct)
        self.assertEqual(list(w.history.gpu_usage["a"]), [37, 0, 40, 20])
        self.assertEqual(list(w.history.gpu_vram_pct["a"]), [20] * 5)
        self.assertEqual(t._query_gtt_memory.call_count, 4)
        self.assertEqual(t._scan_fdinfo_paths.call_count, 1)

    @patch("tempmon.collectors.gpu_xe_extra.time")
    def test_empty_fdinfo_and_late_hwmon(self, clock):
        root = Path(self.tmp.name) / "xe-late"
        clock.monotonic.return_value = 0
        t = gpu_xe_extra._XeDeviceTracker("a", root)
        t.driver = "xe"
        hw = root / "hwmon/hwmon3"
        hw.mkdir(parents=True)
        (hw / "fan1_input").write_text("1100")
        fd = root / "fdinfo"
        fd.write_text("drm-driver: xe\ndrm-client-id: 1\ndrm-cycles-rcs: 10\n")
        t._scan_fdinfo_paths = Mock(side_effect=[[], [(1, str(fd))], None])
        for i in range(11):
            clock.monotonic.return_value = i
            g = t.collect(need_gtt=False)
            self.assertEqual(t._scan_fdinfo_paths.call_count, i // 5 + 1)
            self.assertEqual(g.fan_rpm, None if i < 5 else 1100)
            self.assertEqual(bool(t._prev_fd_clients), i >= 5)

    @patch("tempmon.engine._gpu_hwmon_index", return_value=None)
    def test_fdinfo_baseline_after_interrupted_poll(self, _index):
        w, c, frames = self.polling_worker()
        root = Path(self.tmp.name) / "xe-interrupted"
        t = gpu_xe_extra._XeDeviceTracker("a", root)
        t.driver = "xe"
        w._gpu_extra._trackers["a"] = t
        t._query_gtt_memory = Mock(return_value=(None, None))
        t._scan_fdinfo_paths = Mock(return_value=[(1, str(root))])
        for gap in ({}, MagpieError("GPU unavailable")):
            c.get_gpus.side_effect = [c.get_gpus.return_value, gap, c.get_gpus.return_value]
            for cycles in (10, 20, 90):
                root.write_text(f"drm-driver: xe\ndrm-client-id: 1\ndrm-cycles-rcs: {cycles}\n"
                                f"drm-total-cycles-rcs: {cycles}\n")
                w._poll_once()
            self.assertIsNone(frames[-1].gpus[0].render_pct)
            self.assertEqual(t._prev_fd_clients["1"]["rcs"], 90)

    def test_xe_fan_temporarily_unavailable(self):
        with patch.object(Path, "read_bytes", side_effect=[
            None, BlockingIOError(), b"\xff", b"nan\n", b"0\n", b"1200\n"
        ]):
            for _ in range(4):
                self.assertIsNone(gpu_xe_extra._read_float("fan1_input"))
            self.assertEqual(gpu_xe_extra._read_float("fan1_input"), 0)
            self.assertEqual(gpu_xe_extra._read_float("fan1_input"), 1200)

    def test_worker_storage_history_and_loss(self):
        from test_disk_stats import batch
        from tempmon.magpie_client import DiskBatch

        w, client, frames = self.polling_worker()
        w.set_view_flags(False, {}, False, False)
        w._disk_extra.collect = lambda name: disk_extra.DiskExtraData()
        client.get_gpus.return_value = {}
        def poll(n, gen=1):
            client.get_disks.return_value = DiskBatch(batch(n, ("a", gen, n, n, n)))
            w._poll_once()
            return frames[-1].disks[0]
        poll(1)
        self.assertTrue(poll(1).io_stale)
        self.assertEqual(len(w.history.disk_busy["a"]), 1)
        client.get_disks.side_effect = MagpieError("offline")
        w._poll_once()
        client.get_disks.side_effect = None
        row = poll(2)
        self.assertEqual(row.statistics.gaps, 1)
        self.assertIsNone(row.statistics.average)
        self.assertEqual(poll(3).statistics.average, (1, 1))
        self.assertEqual(poll(4, 2).statistics.session, (0, 0))
        self.assertEqual(len(w.history.disk_busy["a"]), 1)
        client.get_disks.return_value = DiskBatch(batch(5))
        w._poll_once()
        self.assertFalse(w.history.disk_busy)
        client.get_disk_smart.assert_not_called()
        client.get_fans.assert_not_called()
    def test_disk_statistics_gui(self):
        from test_disk_stats import batch, M, NS
        from tempmon.magpie_client import DiskBatch

        win = self.window_with_mock_worker()
        w, client, frames = self.polling_worker(win._worker)
        client.get_gpus.return_value = {}
        w._disk_extra.collect = lambda name: disk_extra.DiskExtraData()
        w.snapshot_ready.connect(win._on_snapshot)
        card = win.disks_card
        card.reset_requested.connect(w.reset_statistics)
        win.resize(400, 620)
        win.show()

        def poll(n):
            client.get_disks.return_value = DiskBatch(batch(
                n, ("a", 1, n*M, n*M, n), ("b", 2, n*M, 0, 0)))
            w._poll_once()
            self.app.processEvents()
        poll(1)
        poll(2)
        a, b = card._rows["a"], card._rows["b"]
        self.assertNotIn("panel", a)
        a["toggle"].click()
        self.assertNotIn("panel", b)
        p = a["panel"]
        b["toggle"].click()
        for lang, label, speed in (("ru", "Чтение", "1 МиБ/с"), ("en", "Read", "1 MiB/s")):
            for theme in ("light", "dark", "auto"):
                self.switch(win, lang, theme)
                self.assertEqual(p.cells[0][1].text(), label)
                self.assertEqual(p.cells[1][1].objectName(), "val")
                self.assertEqual(p.cells[4][1].text(), speed)
                self.assertTrue(p.isVisible())
                self.assertLessEqual(p.width(), 400)
        b["toggle"].click()
        win.hide()
        with patch.object(p, "render") as hidden:
            poll(3)
            hidden.assert_not_called()
        win.show()
        self.app.processEvents()
        self.assertFalse(b["panel"].isVisible())
        self.assertEqual(p.cells[1][1].text(), "2 MiB")

        def confirm(label):
            def choose():
                dialog = self.app.activeModalWidget()
                next(btn for btn in dialog.buttons() if btn.text() == label).click()
            QtCore.QTimer.singleShot(0, choose)
            p.reset.click()
        confirm("Cancel")
        self.assertEqual(p.cells[1][1].text(), "2 MiB")
        with patch("tempmon.ui.cards.time.monotonic_ns", return_value=4*NS):
            confirm("Reset")
        old = frames[-1]
        win._on_snapshot(old)
        self.assertTrue(p.cells[1][1].isHidden())
        poll(4)
        self.assertEqual(p.cells[1][1].text(), "—")
        poll(5)
        self.assertEqual(p.cells[1][1].text(), "0 B")
        self.assertEqual(p.cells[2][1].text(), "5 MiB")
        self.assertEqual(w.sessions.view("b").session, (4*M, 0))
        poll(6)
        self.assertEqual(p.cells[1][1].text(), "1 MiB")
        self.assertEqual(client.get_disks.call_count, 6)
        client.get_disk_smart.assert_not_called()

    def test_smart_manual_gui(self):
        from test_disk_stats import batch
        from tempmon.magpie_client import DiskBatch

        win = self.window_with_mock_worker()
        w, client, frames = self.polling_worker(win._worker)
        client.get_gpus.return_value = {}
        w._disk_extra.collect = lambda name: disk_extra.DiskExtraData()
        w.snapshot_ready.connect(win._on_snapshot)
        win._req_smart.connect(w.fetch_disk_smart)
        w.smart_ready.connect(win._on_smart_ready)
        win.resize(400, 620)
        win.show()
        n = 0

        def poll(gen=1):
            nonlocal n
            n += 1
            listing = batch(n, ("a", gen, n, n, n), ("b", 2, n, n, n))
            listing.disks[0].smart_interface = 1
            listing.disks[1].smart_interface = 0
            client.get_disks.return_value = DiskBatch(listing)
            w._poll_once()
            self.app.processEvents()

        for _ in range(10):
            poll()
        client.get_disk_smart.assert_not_called()
        nv = disks_pb2.SmartData(powered_on_seconds=0, last_update_time=1, partial=True)
        nv.nvme.percent_used = 125
        nv.nvme.critical_warning.codes.extend(["readonly", "<i>new</i>"])
        ata = disks_pb2.SmartData(powered_on_seconds=5000, last_update_time=1, test_result=0)
        ata.ata.failing = True
        for i in range(42):
            ata.ata.attributes.add(id=i, value=0, worst=0, threshold=-1, flags=0,
                                   pretty_unit=i % 5, pretty=300000, name="vendor")
        client.get_disk_smart.side_effect = [nv, ata, None]
        win.disks_card.set_expanded(True)
        rows = win.disks_card._rows
        for lang in ("ru", "en"):
            for theme in ("light", "dark", "auto"):
                self.switch(win, lang, theme)
                for key in ("a", "b"):
                    rows[key]["btn_smart"].click()
                    poll()
                    dialog = win._smart_dialog
                    self.assertTrue(dialog.isVisible())
                    self.assertLessEqual(dialog.width(), 400)
                    self.assertIn("Stale" if lang == "en" else "Устарело", dialog.age.text())
                    labels = [x.text() for x in dialog.findChildren(QtWidgets.QLabel)]
                    self.assertIn("Состояние" if lang == "ru" else "Status", labels)
                    if key == "b":
                        self.assertEqual(dialog.table.rowCount(), 42)
                        item = dialog.table.item(41, 1)
                        poll()
                        self.assertIs(dialog.table.item(41, 1), item)
                    else:
                        self.assertIn("125%", rows[key]["lbl_extra"].text())
                    dialog.close()
        self.assertEqual(client.get_disk_smart.call_count, 2)
        self.assertEqual(client.get_disk_smart.call_args.args, ("b", 2))
        rows["a"]["btn_smart"].click()
        win._smart_dialog.read.click()
        self.assertIn("Previous reading", win._smart_dialog.age.text())
        poll(3)
        self.assertIsNone(win._smart_dialog)
        self.assertNotIn("a", win.smart.last)
        late = win.smart.begin("a")
        poll(4)
        win._on_smart_ready(late, win.smart.last["b"], "")
        self.assertIsNone(win._smart_dialog)
        req = win.smart.begin("b")
        win.hide()
        win._on_smart_ready(req, win.smart.last["b"], "")
        for _ in range(10):
            poll(4)
        self.assertIsNone(win._smart_dialog)
        self.assertEqual(client.get_disk_smart.call_count, 3)
        self.assertEqual(client.get_disks.call_count, n)

    def test_write_worker_hidden(self):
        from test_disk_stats import batch, M, NS
        from tempmon.magpie_client import DiskBatch
        from tempmon.write_detector import PROFILES
        w, client, frames = self.polling_worker()
        w.set_view_flags(False, {}, False, False)
        client.get_gpus.return_value = {}
        w._disk_extra.collect = Mock(return_value=disk_extra.DiskExtraData())
        w.configure_writes(PROFILES["normal"], {})

        def poll(n):
            client.get_disks.return_value = DiskBatch(batch(n, ("a", 1, 0, n*70*M, 0)))
            w._poll_once()
            return frames[-1].disks[0]

        for i in range(1, 33):
            row = poll(i)
        self.assertTrue(row.writes.entered)
        self.assertFalse(poll(32).writes.entered)
        w.reset_statistics(row.statistics.key, 32*NS)
        self.assertEqual(poll(33).writes.fast_ns, 0)
        with patch.object(w.write_monitor, "update", side_effect=ValueError):
            row = poll(34)
        self.assertIsNone(row.writes)
        self.assertEqual(row.statistics.session[1], 70*M)
        self.assertEqual(client.get_disks.call_count, 35)
        self.assertEqual(w._disk_extra.collect.call_count, 34)
        client.get_disk_smart.assert_not_called()
        client.get_fans.assert_not_called()

    def test_write_controls(self):
        from tempmon.ui.write_warnings import WriteDialog, parse_value
        from tempmon.ui.settings_dialog import SettingsDialog
        from tempmon.write_detector import PROFILES
        settings = TempMonSettings.load()
        self.assertEqual(settings.write_mode, "off")
        self.assertEqual(parse_value("1,125"), 1.125)
        for text in ("nan", "inf", "1e900", "1,3.2", "0x4", "1"*50):
            with self.assertRaises(ValueError):
                parse_value(text)
        outer = SettingsDialog(settings, False)
        self.addCleanup(outer.deleteLater)
        def edit():
            dlg = self.app.activeModalWidget()
            dlg.mode.setCurrentIndex(2)
            dlg.profile.setCurrentIndex(2)
            dlg.fields["burst"].setText("0")
            dlg.accept()
            self.assertTrue(dlg.error.text())
            dlg.fields["burst"].setText("10,25")
            dlg.accept()
        QtCore.QTimer.singleShot(0, edit)
        outer.edit_writes()
        self.assertEqual(settings.write_mode, "off")
        outer.apply_to(settings)
        settings.save()
        settings = TempMonSettings.load()
        self.assertEqual(settings.write_mode, "alerts")
        self.assertEqual(settings.effective_limits().values(), (10.25, 4, 2, 2))
        d = WriteDialog(outer, settings)
        d.restore()
        d.accept()
        self.assertEqual(d.values, {})
        self.assertEqual(d.inherited, PROFILES["high"])
        config_file_path().write_text('{"write_limits":{"burst":1e400}}')
        self.assertEqual(TempMonSettings.load().write_limits, {})

    def test_write_cards_and_notifications(self):
        from test_disk_stats import batch, M
        from tempmon.magpie_client import DiskBatch
        win = self.window_with_mock_worker()
        w, client, frames = self.polling_worker(win._worker)
        client.get_gpus.return_value = {}
        w._disk_extra.collect = lambda name: disk_extra.DiskExtraData()
        win.settings.write_mode = "alerts"
        w.configure_writes(*win._write_config())
        win._req_writes.connect(w.configure_writes)
        w.snapshot_ready.connect(win._on_snapshot)
        win.resize(400, 620)
        win.hide()
        with patch.object(win.tray, "showMessage") as notify:
            for n in range(1, 33):
                client.get_disks.return_value = DiskBatch(batch(
                    n, ("a", 1, 0, n*70*M, 0), ("b", 2, 0, n*80*M, 0)))
                w._poll_once()
            self.assertFalse(win.disks_card._rows)
            self.assertEqual(notify.call_count, 2)
            self.assertIn("70 MiB/s", notify.call_args_list[0].args[1])
            self.assertIn("80 MiB/s", notify.call_args_list[1].args[1])
            win._on_snapshot(frames[-1])
            win.show()
            self.app.processEvents()
            row = win.disks_card._rows["a"]
            row["toggle"].click()
            panel = row["panel"]
            for lang, label in (("ru", "Всплеск записи"), ("en", "Write burst")):
                for theme in ("auto", "dark", "light"):
                    self.switch(win, lang, theme)
                    self.assertEqual(row["warning"].text(), label)
                    self.assertIn(label, panel.writes.text())
                    self.assertIn("30/30", panel.writes.text())
                    self.assertLessEqual(panel.width(), 400)
                    self.assertEqual(win.width(), 400)
            def override():
                dlg = self.app.activeModalWidget()
                dlg.fields["burst"].setText("128")
                dlg.accept()
            QtCore.QTimer.singleShot(0, override)
            panel.configure.click()
            self.assertEqual(len(w.write_monitor.devices), 1)
            self.assertNotIn("8:1", config_file_path().read_text())
            self.assertEqual(notify.call_count, 2)
            client.get_disks.side_effect = MagpieError("lost")
            w._poll_once()
            self.assertEqual(row["warning"].text(), "Insufficient data")
            self.assertIn("Episode unconfirmed", panel.writes.text())
            client.get_disks.side_effect = None
            client.get_disks.return_value = DiskBatch(batch(33))
            w._poll_once()
            self.assertFalse(win._write_overrides or win._write_sent or win._write_seen)

    def test_write_cooldown(self):
        from dataclasses import replace
        from test_write_detector import Trace
        from tempmon.disk_stats import Accumulator
        win = self.window_with_mock_worker()
        win.settings.write_mode = "card"
        v = Trace().run(40, 70)
        stats = Accumulator(v.key).view()
        def snap(t, episode, entered=True, hot=False):
            disk = DiskSnapshot("a", statistics=stats,
                                writes=replace(v, episode=episode, entered=entered))
            win._check_alerts(SystemSnapshot(t, CpuSnapshot(temp_c=95 if hot else 30),
                                            [], MemorySnapshot(), [disk]))
        with patch.object(win.tray, "showMessage") as notify, patch(
                "tempmon.ui.main_window.time") as clock:
            clock.monotonic.return_value = 10
            snap(1, 1)
            win.settings.write_mode = "alerts"
            snap(2, 1)
            win.settings.alerts_enabled = False
            snap(3, 2)
            win.settings.alerts_enabled = True
            snap(4, 2)
            notify.assert_not_called()
            snap(5, 3)
            clock.monotonic.return_value = 609
            snap(6, 4, hot=True)
            self.assertEqual(notify.call_count, 2)
            self.assertEqual(notify.call_args.args[0], "CPU overheating")
            clock.monotonic.return_value = 610
            snap(7, 4, False)
            snap(8, 5)
            self.assertEqual(notify.call_count, 3)
            win.settings.alert_cooldown_s = 900
            clock.monotonic.return_value = 1509
            snap(9, 6)
            clock.monotonic.return_value = 1510
            snap(10, 6)
            snap(11, 7)
            self.assertEqual(notify.call_count, 4)
            win._worker.latest_writes = {}
            clock.monotonic.return_value = 2510
            snap(12, 8)
            self.assertEqual(notify.call_count, 4)


class RuntimeTests(unittest.TestCase):
    def test_lock_preserves_winner_and_reacquires(self):
        from tempmon.__main__ import _acquire_lock
        with tempfile.TemporaryDirectory() as root, patch.dict(os.environ, XDG_RUNTIME_DIR=root):
            path = Path(root) / 'tempmon.lock'
            with _acquire_lock():
                self.assertIsNone(_acquire_lock())
                self.assertEqual(path.read_text(), str(os.getpid()))
                self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            with _acquire_lock():
                self.assertEqual(path.read_text(), str(os.getpid()))
            path.unlink()
            target = Path(root) / 'data'
            target.write_text('safe')
            path.symlink_to(target)
            with self.assertRaises(OSError):
                _acquire_lock()
            self.assertEqual(target.read_text(), 'safe')

    def test_runtime_selection(self):
        from tempmon.magpie_client import default_runtime_dir
        with tempfile.TemporaryDirectory() as root:
            base = Path(root)
            link = base / 'link'
            link.symlink_to(base)
            for path in (link, Path('relative'), base / ('x' * 110), base / 'missing'):
                with patch.dict(os.environ, XDG_RUNTIME_DIR=str(path)):
                    self.assertNotEqual(default_runtime_dir(), path)
            base.chmod(0o755)
            with patch.dict(os.environ, XDG_RUNTIME_DIR=root):
                self.assertNotEqual(default_runtime_dir(), base)
                self.assertEqual(base.stat().st_mode & 0o777, 0o755)

    def test_foreign_runtime_rejected(self):
        from tempmon.runtime import private_directory
        with tempfile.TemporaryDirectory() as root, patch('tempmon.runtime.os.getuid',
                                                           return_value=os.getuid() + 1):
            with self.assertRaises(PermissionError), private_directory(Path(root)):
                self.fail('Accepted foreign runtime')

    def test_crash_releases_lock(self):
        import socket
        import subprocess
        import sys
        from tempmon.__main__ import _acquire_lock
        with tempfile.TemporaryDirectory() as root, patch.dict(os.environ, XDG_RUNTIME_DIR=root):
            child = subprocess.Popen([sys.executable, '-c',
                'from tempmon.__main__ import _acquire_lock; import time; '
                'lock = _acquire_lock(); print(bool(lock), flush=True); time.sleep(10)'],
                stdout=subprocess.PIPE)
            with child:
                try:
                    self.assertEqual(child.stdout.readline(), b'True\n')
                    prefix = f'tempmon-magpie-{child.pid}-'
                    stale = Path(root) / (prefix + '1234abcd.ipc')
                    regular = Path(root) / (prefix + '1234abce.ipc')
                    link = Path(root) / (prefix + '1234abcf.ipc')
                    other = Path(root) / f'tempmon-magpie-{os.getpid()}-1234abcd.ipc'
                    for name in (stale, other):
                        with socket.socket(socket.AF_UNIX) as sock:
                            sock.bind(str(name))
                    regular.write_text('safe')
                    link.symlink_to(other)
                    self.assertIsNone(_acquire_lock())
                    self.assertTrue(stale.is_socket())
                finally:
                    child.kill()
            with _acquire_lock():
                self.assertEqual((Path(root) / 'tempmon.lock').read_text(), str(os.getpid()))
                self.assertFalse(stale.exists())
                self.assertTrue(other.is_socket())
                self.assertTrue(link.is_symlink())
                self.assertEqual(regular.read_text(), 'safe')


class LifecycleTests(unittest.TestCase):
    def test_only_one_intervening_restart(self):
        from tempmon.magpie_client import MagpieClient
        from tempmon.proto import ipc_pb2
        client = MagpieClient(Path('fake'))
        good = ipc_pb2.Response()
        good.cpu.cpu.CopyFrom(wire(cpu_pb2.Cpu, total_usage_percent=10))
        with patch.object(client, '_ensure_connected_locked') as connect, patch.object(client, '_start_locked'):
            connect.return_value.request.side_effect = [TimeoutError(), TimeoutError(), good.SerializeToString()]
            with self.assertRaises(MagpieError):
                client.get_cpu()
            self.assertEqual(client.restart_count, 1)
            self.assertEqual(client.get_cpu().total_usage_percent, 10)

    def test_noisy_startup_and_cleanup(self):
        import threading
        from tempmon.magpie_client import MagpieClient
        with tempfile.TemporaryDirectory() as root:
            child = Path(root) / 'child'
            child.write_text('#!/bin/sh\nhead -c 262144 /dev/zero >&2\nexit 9\n')
            child.chmod(0o700)
            client = MagpieClient(child, Path(root))
            with patch('tempmon.magpie_client.NngReqSocket') as sock:
                from tempmon.nng_ipc import NngError
                sock.return_value.dial.side_effect = NngError('dial', 1, 'waiting')
                start = len(os.listdir('/proc/self/fd')), threading.active_count()
                for _ in range(100):
                    with self.assertRaisesRegex(MagpieError, 'rc=9'):
                        client.start(timeout_s=0.5)
                    self.assertIsNone(client._proc)
                    self.assertIsNone(client.socket_url)
                self.assertEqual((len(os.listdir('/proc/self/fd')), threading.active_count()), start)
                self.assertFalse(list(Path(root).glob('*.ipc')))

    def test_quit_during_request(self):
        from tempmon.magpie_client import MagpieClient
        client = MagpieClient(Path('fake'))
        def delayed(payload):
            client.cancel()
            raise TimeoutError()
        with patch.object(client, '_ensure_connected_locked') as connect, patch.object(client, '_start_locked'):
            connect.return_value.request.side_effect = delayed
            with self.assertRaises(MagpieError):
                client.get_cpu()
            self.assertEqual(client.restart_count, 0)


class TelemetryProfileTests(unittest.TestCase):
    def test_refusal_keeps_connection(self):
        from tempmon.magpie_client import MagpieClient
        from tempmon.proto import ipc_pb2
        client = MagpieClient(Path('fake'))
        refused = ipc_pb2.Response()
        refused.error.message = 'Unsupported request'
        good = ipc_pb2.Response()
        good.cpu.cpu.CopyFrom(wire(cpu_pb2.Cpu, total_usage_percent=10))
        with patch.object(client, '_ensure_connected_locked') as connect:
            connect.return_value.request.side_effect = [refused.SerializeToString(), good.SerializeToString()]
            request = ipc_pb2.Request()
            request.get_services.SetInParent()
            with self.assertRaisesRegex(MagpieError, 'Unsupported request'):
                client._send_request(request)
            self.assertEqual(client.get_cpu().total_usage_percent, 10)
            self.assertEqual(client.restart_count, 0)

    def test_request_budget(self):
        from tempmon.magpie_client import MagpieClient
        from tempmon.proto import ipc_pb2
        client = MagpieClient(Path('fake'))
        # Pad a read with one unknown field. REQ0 also sends a four-byte ID.
        with patch.object(client, '_ensure_connected_locked') as connect:
            good = ipc_pb2.Response()
            good.cpu.cpu.CopyFrom(wire(cpu_pb2.Cpu, total_usage_percent=10))
            connect.return_value.request.return_value = good.SerializeToString()
            for size in (4091, 4092, 4093, 4096, 4097):
                length = size - 5
                padding = bytes([128 | (length & 127), length >> 7]) + b'x' * length
                req = ipc_pb2.Request.FromString(b'\x22\x00\x7a' + padding)
                self.assertEqual(req.ByteSize(), size)
                if size <= 4092:
                    self.assertEqual(client._send_request(req), good)
                else:
                    with self.assertRaisesRegex(MagpieError, 'limit'):
                        client._send_request(req)
            self.assertEqual(connect.call_count, 2)

    def test_reply_budget_on_real_socket(self):
        from tempmon.nng_ipc import NngReqSocket, _nng, NngSocket
        import ctypes
        lib = _nng()._lib
        get_size = getattr(lib, 'nng_socket_get_size', None) or lib.nng_getopt_size
        get_size.argtypes = [NngSocket, ctypes.c_char_p, ctypes.POINTER(ctypes.c_size_t)]
        with NngReqSocket() as sock:
            size = ctypes.c_size_t()
            self.assertEqual(get_size(sock._sock, b'recv-size-max', ctypes.byref(size)), 0)
            self.assertEqual(size.value, 16 * 1024 * 1024)


class RuntimeRecoveryTests(unittest.TestCase):
    def test_unsafe_legacy_fallback(self):
        from tempmon.__main__ import main
        import io
        with tempfile.TemporaryDirectory() as root:
            base = Path(root)
            legacy = base / ('tempmon-runtime-' + str(os.getuid()))
            legacy.mkdir(mode=0o755)
            legacy.chmod(0o755)
            TempMonSettings(language='en').save(base / 'tempmon/config.json')
            with patch.dict(os.environ, XDG_RUNTIME_DIR='', XDG_CONFIG_HOME=root), \
                    patch('tempmon.runtime.Path', side_effect=lambda path:
                          base / 'missing' if path.startswith('/run/') else
                          legacy if path.startswith('/tmp/') else Path(path)), \
                    patch.object(Path, 'lstat', return_value=Path('/tmp').lstat()), \
                    patch('sys.stderr', new_callable=io.StringIO) as errors:
                for _ in range(2):
                    self.assertEqual(main(['tempmon']), 1)
                self.assertIn('runtime', errors.getvalue())
                self.assertEqual(legacy.stat().st_mode & 0o777, 0o755)

    def test_reconnect_after_runtime_loss(self):
        from tempmon.magpie_client import MagpieClient
        with tempfile.TemporaryDirectory() as root:
            runtime = Path(root) / 'runtime'
            client = MagpieClient(Path('fake'), runtime)
            with self.assertRaises(MagpieError):
                client.get_cpu()
            runtime.mkdir(mode=0o700)
            with patch('tempmon.magpie_client.subprocess.Popen') as proc, \
                    patch('tempmon.magpie_client.NngReqSocket'):
                proc.return_value.poll.return_value = None
                client.start()
                self.assertTrue(client.is_running())
                client.stop()
