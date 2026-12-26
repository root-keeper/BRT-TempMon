import time
import unittest

from tempmon import i18n
from tempmon.models import DiskSnapshot
from tempmon.proto.disks_pb2 import SmartData
from tempmon.qt_compat import QtWidgets
from tempmon.smart import SmartCache, decode
from tempmon.ui.smart import SmartDialog, details, freshness


class SmartTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    def setUp(self):
        i18n.set_language("en", "C")
        self.raw = SmartData(powered_on_seconds=0, last_update_time=0)

    def test_legacy_nvme(self):
        self.assertIsNone(decode("a", self.raw))
        nv = self.raw.nvme
        nv.percent_used = 125
        nv.ctrl_busy_minutes = 0
        nv.total_data_written = 2**60 + 1
        nv.temp_sensors.extend([300, 320])
        s = decode("a", self.raw)
        self.assertIsNone(s.powered_seconds)
        self.assertIsNone(s.updated)
        self.assertIsNone(s.avail_spare)
        text = str(list(details(s)))
        for part in ("125%", "0 min", "index unknown", "46.85 °C", str(2**60 + 1)):
            self.assertIn(part, text)
        s.updated = int(time.time()) - 3601
        self.assertEqual(freshness(s, False)[0], "Stale")

    def test_table_and_bounds(self):
        for i in range(1000):
            self.raw.ata.attributes.add(id=i, name="x"*500, value=-1, worst=0, threshold=1,
                                        pretty=300000, flags=0xABCD, pretty_unit=i % 5)
        s = decode("a", self.raw)
        self.assertTrue(s.truncated)
        self.assertEqual(len(s.ata_attributes[-1].name), 128)
        dialog = SmartDialog(None, s)
        dialog.show()
        self.app.processEvents()
        table = dialog.table
        self.assertEqual(table.rowCount(), 256)
        self.assertGreater(table.verticalScrollBar().maximum(), 0)
        self.assertEqual([table.item(i, 5).text() for i in range(5)],
                         ["N/A", "300000", "300000 ms", "300000 sectors", "26.850 °C"])
        self.assertEqual(table.item(1, 6).text(), "0xABCD")
        self.assertEqual(table.item(1, 2).text(), "Unknown")
        dialog.close()

    def test_replacements(self):
        cache = SmartCache()
        self.raw.nvme.temp_sensors.extend(range(5000))
        for i in range(5000):
            cache.sync([DiskSnapshot("a", generation=(i,)), DiskSnapshot("b")], False)
            req = cache.begin("a")
            self.assertIsNone(cache.begin("a"))
            s = decode("a", self.raw)
            self.assertEqual(len(s.sensors), 8)
            self.assertTrue(cache.accept(req, s))
            self.assertEqual(len(cache.last), 1)
            late = cache.begin("a")
            self.assertFalse(cache.accept(req, None))
            cache.sync([DiskSnapshot("a", generation=(i+1,))], False)
            self.assertFalse(cache.accept(late, s))
            self.assertFalse(cache.last or cache.pending or cache.failed)

    def test_warning_presence_and_thresholds(self):
        from tempmon.ui.smart import comparisons, warning_text
        nv = self.raw.nvme
        nv.sensors_indexed = True
        nv.temp_sensors.extend([300, 0, 320])
        nv.avail_spare = 0
        nv.spare_thresh = 1
        nv.warn_composite_temp_thresh = 300
        nv.crit_composite_temp_thresh = 320
        self.assertEqual(warning_text(decode("a", self.raw).warnings), "N/A")
        nv.critical_warning.SetInParent()
        s = decode("a", self.raw)
        self.assertEqual(warning_text(s.warnings), "No warnings reported")
        self.assertEqual(list(comparisons(s)), ["Spare below threshold"])
        fields = dict(details(s))
        self.assertEqual(fields["Sensor 2"], "N/A")
        self.assertEqual(fields["Sensor 3"], "46.85 °C")
        nv.critical_warning.codes.extend(["readonly", "future"] + ["z"*100]*1000)
        nv.composite_kelvin = 320
        s = decode("a", self.raw)
        self.assertTrue(s.truncated)
        self.assertEqual(len(s.warnings), 32)
        self.assertEqual(len(s.warnings[-1]), 64)
        self.assertIn("future", warning_text(s.warnings))
        self.assertIn("critical", list(comparisons(s))[-1])
        s.composite_kelvin = 300
        self.assertIn("warning", list(comparisons(s))[-1])
        s.crit_composite_temp_thresh = 299
        self.assertIn("Invalid", list(comparisons(s))[-1])
        s.source_changed = True
        self.assertFalse(list(comparisons(s)))

    def test_ata_status_and_missing(self):
        self.raw.ata.failing = True
        self.raw.ata.bad_sectors = -1
        self.raw.ata.attributes_failing = 0
        self.raw.test_result = SmartData.Success
        self.raw.test_remaining = 23
        self.raw.partial = True
        self.raw.powered_on_seconds = 42
        self.raw.powered_on_valid = False
        self.raw.last_update_time = 100
        self.raw.updated_valid = False
        s = decode("a", self.raw)
        self.assertIsNone(s.powered_seconds)
        self.assertIsNone(s.updated)
        fields = dict(details(s))
        self.assertEqual(fields["ATA SmartFailing"], "Yes")
        self.assertEqual(fields["SMART supported"], "N/A")
        self.assertEqual(fields["Bad sectors"], "Unknown")
        self.assertEqual(fields["Attributes failing now"], "0")
        self.assertNotIn("Remaining", fields)
        self.assertIn("Partial data", fields)
        self.raw.test_result = SmartData.InProgress
        self.raw.ata.failing = False
        fields = dict(details(decode("a", self.raw)))
        self.assertEqual(fields["Remaining"], "23%")
        self.assertEqual(fields["ATA SmartFailing"], "No")
        self.raw.ClearField("test_result")
        self.raw.unknown_test_status = "future"
        self.assertIn("future", str(list(details(decode("a", self.raw)))))
        self.raw.ClearField("unknown_test_status")
        unknown = SmartData.FromString(self.raw.SerializeToString() + b"\x18\x7f")
        self.assertIsNone(decode("a", unknown).test_result)

    def test_diskseq_response(self):
        from unittest.mock import Mock
        from tempmon.magpie_client import MagpieClient
        from tempmon.proto import ipc_pb2
        client = Mock()
        response = ipc_pb2.Response()
        client._send_request.return_value = response
        response.disks.smart.smart.diskseq = 20
        self.assertIsNone(MagpieClient.get_disk_smart(client, "a", 19))
        self.assertEqual(client._send_request.call_args.args[0].get_disks.smart.diskseq, 19)
        response.disks.smart.smart.ClearField("diskseq")
        self.assertIsNotNone(MagpieClient.get_disk_smart(client, "a", 19))

    def test_outage_and_failed_read(self):
        cache = SmartCache()
        rows = [DiskSnapshot("a"), DiskSnapshot("b", generation=(2,))]
        cache.sync(rows, False)
        self.raw.ata.SetInParent()
        for row in rows:
            key = row.disk_id
            cache.accept(cache.begin(key), decode(key, self.raw))
        late = cache.begin("b")
        cache.sync([], True)
        self.assertIsNone(cache.begin("a"))
        self.assertFalse(cache.accept(late, None))
        self.assertEqual(cache.failed, {"a", "b"})
        cache.sync(rows, False)
        self.assertEqual(set(cache.last), {"b"})
        old = cache.last["b"]
        cache.accept(cache.begin("b"), None)
        self.assertIs(cache.last["b"], old)
        self.assertIn("b", cache.failed)

    def test_unknown_unit_and_flag_presence(self):
        from tempmon.ui.smart import ata_row
        attr = self.raw.ata.attributes.add(id=12, pretty=1234567, value=0, flags=0)
        self.assertEqual(ata_row(decode("a", self.raw).ata_attributes[0])[-2:], ("N/A", "0x0000"))
        attr.ClearField("flags")
        self.assertEqual(ata_row(decode("a", self.raw).ata_attributes[0])[-1], "N/A")
        self.raw.powered_on_valid = True
        self.assertEqual(decode("a", self.raw).powered_seconds, 0)
