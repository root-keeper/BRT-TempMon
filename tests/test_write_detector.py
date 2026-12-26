import unittest

from tempmon.write_detector import Detector, Limits, MIB, NS, PROFILES


class Trace:
    def __init__(self, limits=PROFILES["normal"]):
        self.d = Detector(("boot", 1, "8:0"), limits)
        self.now = 0

    def run(self, seconds, rate, period=10):
        for _ in range(round(seconds / period)):
            dt = round(period * NS)
            self.now += dt
            v = self.d.add(self.now, dt, round(rate * MIB * period))
        return v


class DetectorTests(unittest.TestCase):
    def test_exact_and_recovery(self):
        for p in (.5, 1, 5, 10):
            t = Trace()
            v = t.run(30, 64, p)
            self.assertEqual((v.fast_rate, v.episode), (64, 0))
            self.assertTrue(t.run(p, 64, p).entered)
            self.assertTrue(t.run(80, 46, p).burst)
            self.assertTrue(t.run(30, 0, p).burst)
            self.assertFalse(t.run(30, 0, p).burst)
            self.assertTrue(t.run(30+p, 64, p).entered)

    def test_split_and_capacity(self):
        t = Trace()
        t.run(28, 1, 7)
        self.assertAlmostEqual(t.run(7, 4, 7).fast_rate, 51/30)
        t.run(21, 0, 7)
        self.assertAlmostEqual(t.run(7, 10, 7).minute_rate, 96/60)
        self.assertAlmostEqual(t.run(57, 0, 1).minute_rate, .5)
        self.assertIsNone(t.run(60, 200, .25).fast_rate)
        self.assertEqual(t.d.count, 64)

    def test_minutes(self):
        for count in (1, 7, 8, 10):
            t = Trace()
            for i in range(10):
                v = t.run(60, 8 if i >= 10-count else 0)
                self.assertEqual(v.sustained, i == 9 and count >= 8)
            self.assertEqual(v.elevated, count)
            if v.sustained:
                self.assertTrue(t.run(120, 0).sustained)
                self.assertTrue(t.run(60, 6).sustained)
                self.assertFalse(t.run(180, 0).sustained)
        t = Trace()
        self.assertTrue(t.run(60, 200).burst)
        self.assertFalse(t.run(540, 0).sustained)

    def test_learning(self):
        for rate in (0, 3):
            t = Trace()
            self.assertIsNone(t.run(1440, rate).baseline)
            v = t.run(60, rate)
            self.assertEqual((v.baseline, v.learned, v.thresholds), (rate, 15, (64, max(8, rate*4))))
            self.assertEqual(t.run(600, 9).sustained, rate == 0)
        t = Trace()
        self.assertEqual(t.run(7200, 8).learned, 0)
        self.assertEqual(t.run(780, 0).learned, 0)
        self.assertEqual(t.run(7200, 0).learned, 60)

    def test_frozen_and_gap(self):
        t = Trace(Limits(1, 4, 100, 2))
        t.run(1500, .5)
        t.run(360, 1.5)
        v = t.run(60, 3)
        self.assertTrue(v.entered is False and v.burst)
        t.d.gap()
        self.assertTrue(t.d.view().uncertain)
        w = t.run(900, 3)
        self.assertEqual((w.episode, w.thresholds, w.entered), (v.episode, v.thresholds, False))

    def test_limits(self):
        for bad in (0, -1, float("nan"), float("inf"), 10**400, True, "4"):
            with self.assertRaises(ValueError):
                Limits(bad, 1, 2, 3)
        with self.assertRaises(ValueError):
            Limits(1, .9, 2, 3)

    def test_same_counters_same_observation(self):
        def replay():
            t = Trace()
            return [t.run(10, 70) for _ in range(180)]
        copy, repeated = replay(), replay()
        self.assertEqual(copy, repeated)
        self.assertEqual(sum(v.entered for v in copy), 1)
        self.assertTrue(copy[-1].burst and copy[-1].sustained)

    def test_jitter(self):
        t = Trace()
        for i in range(200):
            p = (4.75, 5.25, 4.5, 5.5)[i % 4]
            v = t.run(p, 64, p)
            if t.now >= 30*NS:
                self.assertEqual(v.fast_rate, 64)
            if t.now >= 60*NS:
                self.assertEqual(v.minute_rate, 64)

    def test_hysteresis_boundary_and_split_recovery(self):
        t = Trace(Limits(100, 1, 10, 1))
        v = t.run(600, 100)
        self.assertTrue(v.sustained and v.burst)
        v = t.run(120, 70)
        self.assertTrue(v.burst)
        v = t.run(180, 7)
        self.assertTrue(v.sustained and not v.burst)
        self.assertTrue(t.run(120, 0).sustained)
        self.assertFalse(t.run(60, 0).episode)

    def test_delayed_baseline_and_fixed_threshold(self):
        t = Trace()
        t.run(15*60, 0)
        t.run(10*60, 4)
        self.assertEqual(t.d.base, 0)
        # Start an episode with the old absolute minimum just as the median rises.
        t.run(5*60, 7)
        t.run(5*60, 4)
        t.run(5*60, 6)
        self.assertEqual(t.d.base, 2)
        v = t.run(60, 70)
        self.assertTrue(v.burst)
        self.assertEqual(v.thresholds[1], 8)
        self.assertGreater(v.baseline, 2)
        self.assertGreater(t.run(120, 0).thresholds[1], 8)
