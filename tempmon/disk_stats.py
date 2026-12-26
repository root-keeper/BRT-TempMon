"""RAM-only block accounting. All timestamps come from the same Linux host."""
from collections import Counter
from dataclasses import dataclass
from tempmon.proto import disks_pb2

NS = 1_000_000_000
Pair = tuple[int, int]
Rates = tuple[float, float]
Key = tuple[str, int, str]


@dataclass(frozen=True, slots=True)
class Sample:
    mono: int
    boot: int
    read: int
    written: int
    ticks: int


@dataclass(frozen=True, slots=True)
class Delta:
    """One uninterrupted interval. A consumer must reset windows on discontinuity."""
    key: Key
    end_ns: int
    duration_ns: int
    read: int
    written: int


@dataclass(frozen=True, slots=True)
class Statistics:
    key: Key
    epoch: int
    kernel: Pair | None
    session: Pair | None
    minimum: Rates | None
    average: Rates | None
    maximum: Rates | None
    busy_avg: float | None
    busy_max: float | None
    elapsed: int
    covered: int
    busy_covered: int
    gaps: int
    clipped: int
    reason: str
    stale: bool


@dataclass(slots=True)
class Accumulator:
    key: Key
    epoch: int = 0
    barrier: int = 0
    reason: str = ""
    last: Sample | None = None
    start: int = 0
    read: int = 0
    written: int = 0
    valid_read: int = 0
    valid_written: int = 0
    minimum: Rates | None = None
    maximum: Rates | None = None
    covered: int = 0
    busy: int = 0
    busy_covered: int = 0
    busy_max: float | None = None
    gaps: int = 0
    clipped: int = 0
    interrupted: bool = False

    def interrupt(self):
        if self.last and not self.interrupted:
            self.gaps += 1
            self.interrupted = True

    def add(self, s: Sample, period_ms: int) -> Delta | None:
        if s.mono <= self.barrier:
            return None
        old = self.last
        if not old:
            self.start = s.boot
            self.last = s
            return None
        dt = s.mono - old.mono
        db = s.boot - old.boot
        if dt <= 0 or db <= 0:
            return None
        r, w = s.read - old.read, s.written - old.written
        if r < 0 or w < 0:
            self.__init__(self.key, self.epoch, self.barrier, "counter")
            self.last = s
            self.start = s.boot
            return None

        self.read += r
        self.written += w
        if dt > 3 * period_ms * 1_000_000 or abs(db - dt) > NS // 4:
            self.interrupt()
        self.last = s
        if self.interrupted:
            self.interrupted = False
            return None

        self.valid_read += r
        self.valid_written += w
        self.covered += dt
        speeds = (r * NS / dt, w * NS / dt)
        self.minimum = tuple(map(min, self.minimum or speeds, speeds))
        self.maximum = tuple(map(max, self.maximum or speeds, speeds))
        busy = (s.ticks - old.ticks) * 1_000_000
        if busy < 0:
            self.gaps += 1
        else:
            self.clipped += int(busy > dt)
            busy = min(dt, busy)
            self.busy += busy
            self.busy_covered += dt
            self.busy_max = max(self.busy_max or 0., 100 * busy / dt)
        return Delta(self.key, s.mono, dt, r, w)

    def view(self) -> Statistics:
        s = self.last
        avg = None
        if self.covered:
            avg = self.valid_read * NS / self.covered, self.valid_written * NS / self.covered
        return Statistics(
            self.key, self.epoch, (s.read, s.written) if s else None,
            (self.read, self.written) if s else None, self.minimum, avg, self.maximum,
            100 * self.busy / self.busy_covered if self.busy_covered else None,
            self.busy_max, s.boot - self.start if s else 0, self.covered, self.busy_covered,
            self.gaps, self.clipped, self.reason, self.interrupted or not s,
        )


class Sessions:
    """Single worker owner. An incomplete enumeration cannot evict devices."""
    def __init__(self):
        self.active: dict[Key, Accumulator] = {}
        self.names: dict[str, Key] = {}
        self.sequence = self.started = self.period = 0
        self.backend = self.boot = ""
        self.counter_resets: set[Key] = set()
        self.rejected_times: set[Key] = set()
        self.deltas: dict[Key, Delta] = {}

    def interrupt(self):
        self.deltas.clear()
        for acc in self.active.values():
            acc.interrupt()

    def reset(self, key: Key, barrier: int):
        acc = self.active.get(key)
        if acc and barrier > acc.barrier:
            self.active[key] = Accumulator(key, barrier, barrier, "reset")
            self.deltas.pop(key, None)

    def update(self, batch, period_ms: int) -> bool:
        """Return False to keep the previous rows on a stale or repeated response."""
        self.deltas.clear()
        self.counter_resets.clear()
        self.rejected_times.clear()
        if batch is None or not batch.HasField("complete"):  # legacy backend
            self.active.clear()
            self.names.clear()
            self.started = self.sequence = 0
            return True
        if not batch.complete:
            self.interrupt()
            return False
        if not (batch.started_ns and batch.backend_id and batch.boot_id and batch.sequence):
            self.active.clear()
            self.names.clear()
            return True
        same_boot = batch.boot_id == self.boot
        restart = batch.backend_id != self.backend
        if same_boot and (batch.started_ns <= self.started or
                          (not restart and batch.sequence <= self.sequence)):
            return False
        if restart or batch.sequence != self.sequence + 1 or period_ms != self.period:
            self.interrupt()
        self.boot, self.backend = batch.boot_id, batch.backend_id
        self.sequence, self.started, self.period = batch.sequence, batch.started_ns, period_ms

        generations = Counter(d.io_sample.diskseq for d in batch.disks)
        devices = Counter(d.io_sample.dev for d in batch.disks)
        names = Counter(d.id for d in batch.disks)
        active, current = {}, {}
        for disk in batch.disks:
            io = disk.io_sample
            if (not io.leaf or not io.diskseq or not io.dev or not disk.id
                    or generations[io.diskseq] != 1 or devices[io.dev] != 1 or names[disk.id] != 1
                    or (disk.HasField("kind") and disk.kind in (
                        disks_pb2.iSCSI, disks_pb2.Floppy, disks_pb2.Optical))):
                continue
            key = self.boot, io.diskseq, io.dev
            acc = self.active.get(key)
            if acc is None:
                acc = Accumulator(key, reason="device" if disk.id in self.names else "")
            active[key] = acc
            current[disk.id] = key
            if (not io.valid or io.monotonic_ns < self.started or not io.boottime_ns
                    or not io.HasField("io_ticks_ms") or not disk.HasField("rx_bytes_total")
                    or not disk.HasField("tx_bytes_total")):
                acc.interrupt()
                continue
            previous = acc.last
            delta = acc.add(Sample(io.monotonic_ns, io.boottime_ns, disk.rx_bytes_total,
                                   disk.tx_bytes_total, io.io_ticks_ms), period_ms)
            if previous is acc.last:
                self.rejected_times.add(key)
            elif (previous and
                    (acc.last.written < previous.written or acc.last.read < previous.read)):
                self.counter_resets.add(key)
            if delta:
                self.deltas[key] = delta
        self.active, self.names = active, current
        return True

    def view(self, name: str) -> Statistics | None:
        key = self.names.get(name)
        return self.active[key].view() if key else None
