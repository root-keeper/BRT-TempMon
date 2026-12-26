"""Passive block-write observations for one generation. Source time in ns, rates in MiB/s."""
from array import array
from collections import deque
from dataclasses import dataclass
from math import isfinite
from statistics import median

NS = 10**9
MIB = 2**20
FAST = 30 * NS
MINUTE = 60 * NS


@dataclass(frozen=True, slots=True)
class Limits:
    burst: float
    burst_factor: float
    sustained: float
    sustained_factor: float

    def __post_init__(self):
        for value, minimum in zip(self.values(), (0.001, 1, 0.001, 1)):
            if (type(value) not in (int, float) or not minimum <= value <= 1_000_000
                    or not isfinite(value)):
                raise ValueError("Invalid write threshold")

    def values(self):
        return self.burst, self.burst_factor, self.sustained, self.sustained_factor

    def thresholds(self, base):
        if base is None:
            return self.burst, self.sustained
        return max(self.burst, self.burst_factor * base), max(
            self.sustained, self.sustained_factor * base)


PROFILES = {
    "low": Limits(128, 12, 16, 6),
    "normal": Limits(64, 8, 8, 4),
    "high": Limits(16, 4, 2, 2),
}


@dataclass(frozen=True, slots=True)
class Observation:
    key: tuple
    episode: int
    entered: bool
    burst: bool
    sustained: bool
    fast_rate: float | None
    minute_rate: float | None
    thresholds: tuple[float, float]
    baseline: float | None
    learned: int
    fast_ns: int
    minutes: int
    elevated: int
    recovering: bool
    limits: Limits

    @property
    def uncertain(self):
        return self.fast_rate is None or (self.sustained and self.minutes < 10)


class Detector:
    def __init__(self, key, limits=PROFILES["normal"]):
        self.key = key
        self.limits = limits
        self.history = deque(maxlen=60)
        self.base = None
        self.thresholds = limits.thresholds(None)
        self.episode = 0
        self.burst = self.sustained = False
        # Source counters and timestamps are uint64. Keep one point before the cut.
        self.times = array("Q", [0]) * 64
        self.bytes = array("Q", [0]) * 64
        self.minutes = deque(maxlen=10)
        self.gap()

    def gap(self):
        """Keep learned history and unconfirmed episode across a short interruption."""
        self.count = self.head = self.covered = 0
        self.minutes.clear()
        self.total = self.boundary = self.minute_start = 0
        self.carry = 0
        self.fast = self.low_since = None
        self.low_minutes = 0
        self.candidate = self.exclude = False

    def view(self, entered=False):
        high = sum(rate >= self.thresholds[1] for rate, _ in self.minutes)
        return Observation(
            self.key, self.episode, entered, self.burst, self.sustained,
            self.fast, self.minutes[-1][0] if self.minutes else None,
            self.thresholds, self.base, len(self.history),
            self.covered, len(self.minutes), high,
            bool(self.low_minutes or self.low_since is not None), self.limits)

    def add(self, end, duration, written):
        """Consume a validated interval. Caller handles generation and long gaps."""
        start = end - duration
        if not 0 < duration <= 15 * NS or written < 0:
            self.gap()
            return self.view()
        if self.count and self.times[self.head] != start:
            self.gap()
        if not self.count:
            self.times[0], self.bytes[0] = start, 0
            self.count = 1
            self.boundary = start + MINUTE
        self.total += written
        self.head = (self.head + 1) % 64
        self.times[self.head], self.bytes[self.head] = end, self.total
        self.count = min(64, self.count + 1)
        previous = self.episode
        self._slide(end)
        self.exclude |= bool(previous or self.burst or self.candidate)
        if end >= self.boundary:
            # Split only the crossing interval, preserving the remainder.
            tail = written * (end - self.boundary) / duration
            rate = ((self.total - self.minute_start) + self.carry - tail) / (60 * MIB)
            self._close_minute(rate)
            self.minute_start = self.total
            self.carry = tail
            self.boundary += MINUTE
            self.exclude = end > self.boundary - MINUTE and bool(
                previous or self.burst or self.candidate or self.sustained)
        if self.burst or self.sustained:
            self.episode = previous or end
        else:
            self.episode = 0
            self.thresholds = self.limits.thresholds(self.base)
        return self.view(bool(self.episode and not previous))

    def _slide(self, end):
        left = end - FAST
        first = (self.head + 1 - self.count) % 64
        while self.times[(first + 1) % 64] <= left:
            first = (first + 1) % 64
            self.count -= 1
        t, value = self.times[first], self.bytes[first]
        self.covered = min(FAST, end - t)
        if t > left or self.count < 4:
            self.fast = self.low_since = None
            self.candidate = False
            return
        second = (first + 1) % 64
        t1, next_value = self.times[second], self.bytes[second]
        clipped = (next_value - value) * (left - t) / (t1 - t)
        self.fast = (self.total - value - clipped) / (30 * MIB)
        threshold = self.thresholds[0]
        high = self.fast >= threshold
        if high and self.candidate:
            self.burst = True
        self.candidate = high
        if self.burst and self.fast < 0.7 * threshold:
            if self.low_since is None:
                self.low_since = end
            elif end - self.low_since >= FAST:
                self.burst = False
                self.low_since = None
        else:
            self.low_since = None

    def _close_minute(self, rate):
        threshold = self.thresholds[1]
        outgoing = self.minutes[0] if len(self.minutes) == 10 else None
        self.minutes.append((rate, not self.exclude and rate < threshold))
        if len(self.minutes) == 10:
            if self.sustained:
                self.low_minutes = self.low_minutes + 1 if rate < 0.7 * threshold else 0
                if self.low_minutes == 3:
                    self.sustained = False
                    self.low_minutes = 0
            elif sum(v >= threshold for v, _ in self.minutes) >= 8:
                self.sustained = True
                self.minutes[-1] = (rate, False)
        if outgoing and outgoing[1]:
            self.history.append(outgoing[0])
            if len(self.history) >= 15:
                self.base = median(self.history)
