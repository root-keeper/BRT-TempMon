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
                         ["N/A", "300000", "300000 ms", "300000 sectors", "26.85 °C"])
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
