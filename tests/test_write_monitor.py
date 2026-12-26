import unittest
from unittest.mock import patch

from test_disk_stats import batch, M, NS, Sessions
from tempmon.write_detector import PROFILES, Detector
from tempmon.write_monitor import WriteMonitor


class MonitorTests(unittest.TestCase):
    def setUp(self):
        self.s = Sessions()
        self.m = WriteMonitor()
        self.m.configure(PROFILES["normal"], {})
        self.n = 0

    def feed(self, n=None, period=1000, generation=1, **kw):
        self.n = n or self.n + 1
        msg = batch(self.n, ("a", generation, 0, self.n*70*M, 0),
                    ("b", 20, 0, 0, 0), **kw)
        fresh = self.s.update(msg, period)
        return self.m.update(self.s, fresh, period)

    def test_duplicates_gaps(self):
        for _ in range(31):
            v = self.feed()["a"]
        self.assertFalse(self.feed(31)["a"].entered)
        v = self.feed()["a"]
        self.assertTrue(v.entered)
        self.assertFalse(self.feed(32)["a"].entered)
        self.s.interrupt()
        w = self.feed()["a"]
        self.assertTrue(w.uncertain)
        self.assertEqual(w.episode, v.episode)
        for _ in range(40):
            w = self.feed()["a"]
        self.assertEqual((w.episode, w.entered), (v.episode, False))
        self.assertTrue(self.feed(self.n+2)["a"].uncertain)
        self.assertTrue(self.feed(backend="new")["a"].uncertain)
        self.assertTrue(self.feed(period=500)["a"].uncertain)
        self.assertFalse(self.feed(sleep=600)["a"].episode)

    def test_stricter_period(self):
        self.feed()
        self.assertEqual(self.feed(seconds=2.5)["a"].fast_ns, 1.5*NS)
        v = self.feed(seconds=4.01)["a"]
        self.assertEqual(v.fast_ns, 0)
        self.assertEqual(self.s.view("a").covered, 3010000000)

    def test_config_churn_and_failure(self):
        for _ in range(40):
            v = self.feed()
        key = v["a"].key
        self.m.configure(PROFILES["normal"], {key: PROFILES["low"]})
        v = self.feed()
        self.assertEqual((v["a"].fast_ns, v["b"].fast_ns), (0, 30*NS))
        with patch.object(Detector, "add", side_effect=ValueError):
            self.assertEqual(self.feed(), {})
        self.assertEqual(self.s.view("a").session[1], 41*70*M)
        self.feed(generation=2)
        self.assertNotIn(key, self.m.overrides)
        self.assertNotIn(key, self.m.devices)
        self.m.configure(None, {})
        self.assertFalse(self.m.devices or self.m.last_valid)

    def test_counter_and_sleep(self):
        for _ in range(40):
            v = self.feed()
        self.assertTrue(self.feed(sleep=10)["a"].burst)
        fresh = self.s.update(batch(42, ("a", 1, 0, 0, 0), sleep=10), 1000)
        v = self.m.update(self.s, fresh, 1000)
        self.assertFalse(v["a"].burst)
        self.assertEqual(len(self.m.devices), 1)
        self.m.update(self.s, self.s.update(batch(43), 1000), 1000)
        self.assertFalse(self.m.devices)

    def test_bad_clock(self):
        self.feed()
        msg = batch(2, ("a", 1, 0, 100*M, 0))
        msg.disks[0].io_sample.boottime_ns = NS
        self.m.update(self.s, self.s.update(msg, 1000), 1000)
        self.assertEqual(self.feed(3, seconds=2.4)["a"].fast_ns, 0)

    def test_disconnect_duration_and_retention(self):
        for i in range(1, 152):
            msg = batch(i, ("a", 1, 0, i*10*M, 0), seconds=i*10)
            v = self.m.update(self.s, self.s.update(msg, 10000), 10000)["a"]
        self.assertEqual(v.baseline, 1)
        self.s.interrupt()
        for i, sleep, expected in ((152, 589, 1), (153, 589, 1), (154, 1179, None)):
            msg = batch(i, ("a", 1, 0, i*10*M, 0), seconds=i*10, sleep=sleep)
            v = self.m.update(self.s, self.s.update(msg, 10000), 10000)["a"]
            self.assertEqual(v.baseline, expected)
            self.assertTrue(v.uncertain)
            self.assertEqual(v.fast_ns, 10*NS if i == 153 else 0)
