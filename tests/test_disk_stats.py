import unittest

from tempmon.disk_stats import NS, Sessions
from tempmon.proto import disks_pb2

M = 2**20


def batch(n, *devices, seconds=None, backend="a", sleep=0):
    mono = int((n if seconds is None else seconds) * NS)
    listing = disks_pb2.DisksResponse.DiskList(
        complete=True, started_ns=mono-1, sequence=n, backend_id=backend, boot_id="boot")
    for name, generation, read, written, ticks in devices:
        d = listing.disks.add(id=name, rx_bytes_total=read, tx_bytes_total=written,
                              capacity_bytes=1, is_system=False, busy_percent=0,
                              response_time_ms=0, rx_speed_bytes_ps=0, tx_speed_bytes_ps=0,
                              ejectable=False, sector_size=4096)
        d.io_sample.CopyFrom(disks_pb2.IoSample(
            valid=True, leaf=True, dev=f"8:{generation}", diskseq=generation,
            monotonic_ns=mono, boottime_ns=mono+sleep*NS, io_ticks_ms=ticks, rates_valid=True))
    return listing


class SessionTests(unittest.TestCase):
    def setUp(self):
        self.s = Sessions()

    def feed(self, n, w, ticks=0, period=1000, **kwargs):
        self.s.update(batch(n, ("a", 1, 2**60+n, w, ticks), **kwargs), period)
        return self.s.view("a")

    def test_reference(self):
        v = self.feed(1, 0)
        self.assertEqual(v.session, (0, 0))
        self.assertIsNone(v.minimum)
        self.feed(2, M, 500)
        v = self.feed(3, M, 800, seconds=5)
        self.assertEqual((v.minimum[1], v.average[1], v.maximum[1]), (0, M/4, M))
        self.assertEqual((v.busy_avg, v.busy_max), (20, 50))
        self.assertEqual(self.s.deltas[v.key].written, 0)
        v = self.feed(4, 3*M, 900, seconds=15)
        self.assertEqual((v.elapsed, v.covered, v.gaps), (14*NS, 4*NS, 1))
        self.assertEqual(v.session, (3, 3*M))
        self.assertEqual(v.average[1], M/4)
        self.assertFalse(self.s.deltas)

    def test_pause_loss_duplicate_restart(self):
        self.feed(1, 1)
        self.feed(1, 100)
        self.feed(2, 200, seconds=1)
        v = self.feed(2, 3)
        self.assertEqual(v.average, (1, 2))
        self.s.interrupt()
        self.feed(2, 4)
        self.feed(3, 100)
        self.feed(4, 200, sleep=60)
        self.feed(6, 300, sleep=60)
        self.feed(7, 400, sleep=60, period=500)
        self.s.update(batch(1, ("a", 1, 2**60+8, 500, 0), seconds=8,
                            backend="b", sleep=60), 500)
        self.assertFalse(self.s.update(batch(8, seconds=7.5), 500))
        v = self.s.view("a")
        self.assertEqual((v.gaps, v.session[1], v.maximum[1]), (5, 499, 2))
        self.assertEqual(v.elapsed, 67*NS)

    def test_busy_wrap_clip_and_reset(self):
        self.feed(1, 100, 50)
        self.feed(2, 200, 1500)
        v = self.feed(3, 300, 1)
        self.assertEqual((v.busy_covered, v.covered, v.clipped, v.busy_avg), (NS, 2*NS, 1, 100))
        v = self.feed(4, 20)
        self.assertEqual((v.reason, v.session, v.average), ("counter", (0, 0), None))

    def test_partial_missing_and_zero(self):
        self.feed(1, 1)
        bad = batch(2)
        bad.complete = False
        self.assertFalse(self.s.update(bad, 1000))
        self.assertTrue(self.s.view("a").stale)
        for n, field in enumerate(("valid", "io_ticks_ms", "boottime_ns"), 3):
            bad = batch(n, ("a", 1, 0, 0, 0))
            bad.disks[0].io_sample.ClearField(field)
            self.s.update(bad, 1000)
        v = self.feed(6, 11)
        self.assertEqual((v.gaps, v.session[1], v.average), (1, 10, None))
        v = self.feed(7, 11)
        self.assertEqual((v.average[1], v.busy_avg), (0, 0))

    def test_reset_rename_replacement(self):
        for n in range(1, 6):
            name = "a" if n < 3 else "c"
            self.s.update(batch(n, (name, 1, n, n, n), ("b", 2, n, n, n)), 1000)
            if n == 2:
                self.s.reset(self.s.view("a").key, 3*NS)
            if n == 3:
                self.assertIsNone(self.s.view("a"))
                self.assertIsNone(self.s.view("c").session)
        self.assertEqual(self.s.view("c").session, (1, 1))
        self.assertEqual(self.s.view("b").session, (4, 4))
        self.s.update(batch(6, ("c", 3, 1, 2, 3)), 1000)
        self.assertEqual(self.s.view("c").reason, "device")
        self.assertIsNone(self.s.view("b"))
        self.s.update(batch(7), 1000)
        self.assertFalse(self.s.active)

    def test_churn_and_ambiguous(self):
        for n in range(1, 5001):
            self.s.update(batch(n, (str(n), n, n, n, n)), 1000)
            self.assertEqual((len(self.s.active), len(self.s.names)), (1, 1))
        msg = batch(5001, ("a", 1, 0, 0, 0), ("b", 1, 0, 0, 0),
                    ("c", 2, 0, 0, 0), ("d", 3, 0, 0, 0), ("e", 4, 0, 0, 0))
        msg.disks[2].io_sample.leaf = False
        msg.disks[3].kind = disks_pb2.iSCSI
        msg.disks[4].io_sample.ClearField("diskseq")
        self.s.update(msg, 1000)
        self.assertFalse(self.s.active)
