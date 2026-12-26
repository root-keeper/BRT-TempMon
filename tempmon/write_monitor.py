"""Worker-owned adapter from validated session deltas to passive observations."""
from tempmon.write_detector import Detector, Limits, NS


class WriteMonitor:
    def __init__(self):
        self.default: Limits | None = None
        self.overrides = {}
        self.devices = {}
        self.last_valid = {}
        self.need_reference = set()

    def reset(self, key):
        self.need_reference.discard(key)
        self.devices.pop(key, None)
        self.last_valid.pop(key, None)

    def configure(self, default, overrides):
        for key, detector in list(self.devices.items()):
            if default is None or detector.limits != overrides.get(key, default):
                self.reset(key)
        self.default = default
        self.overrides = dict(overrides) if default else {}

    def update(self, sessions, fresh, period_ms):
        if self.default is None:
            return {}
        for key in self.devices.keys() - sessions.active.keys():
            self.reset(key)
        for key in self.overrides.keys() - sessions.active.keys():
            del self.overrides[key]
        views = {}
        for name, key in sessions.names.items():
            try:
                views[name] = self._observe(sessions, key, fresh, period_ms)
            except Exception:
                # A bad observation must never interrupt accounting or other drives.
                self.reset(key)
        return views

    def _observe(self, sessions, key, fresh, period_ms):
        acc = sessions.active[key]
        sample = acc.last
        delta = sessions.deltas.get(key)
        detector = self.devices.get(key)
        if detector is None or key in sessions.counter_resets:
            detector = self.devices[key] = Detector(key, self.overrides.get(key, self.default))
            self.last_valid.pop(key, None)
            delta = None  # First sample after enabling/reconfiguration is a reference.
        if key in sessions.rejected_times:
            self.need_reference.add(key)
        elif fresh and sample and not acc.interrupted and key in self.need_reference:
            self.need_reference.discard(key)
            delta = None
        if sample and sample.boot - self.last_valid.get(key, sample.boot) >= 600 * NS:
            detector = self.devices[key] = Detector(key, detector.limits)
            self.last_valid.pop(key, None)
            delta = None
        if sample and not acc.interrupted:
            self.last_valid.setdefault(key, sample.boot)
        if delta and delta.duration_ns <= period_ms * 1_500_000:
            self.last_valid[key] = sample.boot
            return detector.add(delta.end_ns, delta.duration_ns, delta.written)
        if fresh or acc.interrupted or period_ms != sessions.period:
            detector.gap()
        return detector.view()
