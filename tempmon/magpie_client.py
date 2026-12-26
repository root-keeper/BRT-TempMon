"""Process supervisor and Protobuf IPC client for TempMon's dedicated Magpie instance."""

from __future__ import annotations

import logging
import os
import secrets
import shutil
import stat
import subprocess
import threading
import time
from pathlib import Path
from typing import Any, Callable

from tempmon.nng_ipc import NngError, NngReqSocket
from tempmon.proto import (
    cpu_pb2,
    disks_pb2,
    fan_pb2,
    gpus_pb2,
    ipc_pb2,
    memory_pb2,
    processes_pb2,
)

from tempmon.runtime import default_runtime_dir, private_directory

log = logging.getLogger(__name__)


def find_magpie_binary(base_dir: Path | None = None) -> Path:
    """Locate standalone tempmon-magpie without touching Mission Center / Flatpak."""
    env_bin = os.environ.get("TEMPMON_MAGPIE_BIN")
    if env_bin:
        p = Path(env_bin)
        if p.is_file() and os.access(p, os.X_OK):
            return p

    root = base_dir or Path(__file__).resolve().parent.parent
    candidates = [
        root / "bin" / "tempmon-magpie",
        Path("/usr/lib/tempmon/tempmon-magpie"),
        Path("/usr/local/lib/tempmon/tempmon-magpie"),
    ]
    for cand in candidates:
        if cand.is_file() and os.access(cand, os.X_OK):
            return cand

    which_bin = shutil.which("tempmon-magpie")
    if which_bin:
        return Path(which_bin)

    raise FileNotFoundError(
        "Standalone tempmon-magpie binary not found. Run scripts/build_magpie.sh first."
    )


class MagpieError(RuntimeError):
    """Raised when Magpie IPC or process supervision fails."""


class MagpieRefusal(MagpieError):
    """The peer answered successfully but declined the operation."""


class DiskBatch(list):
    """Keep the original iterable API and its atomic enumeration metadata."""
    def __init__(self, listing):
        super().__init__(listing.disks)
        self.listing = listing


class MagpieClient:
    """Manages a private Magpie child process and communicates via NNG + Protobuf."""

    def __init__(
        self,
        magpie_bin: Path | None = None,
        runtime_dir: Path | None = None,
        minimal_warmup: bool = True,
        recv_timeout_ms: int = 2500,
        interrupted: Callable[[], bool] = lambda: False,
    ) -> None:
        self.magpie_bin = magpie_bin or find_magpie_binary()
        self.runtime_dir = runtime_dir or default_runtime_dir()
        self.minimal_warmup = minimal_warmup
        self.recv_timeout_ms = recv_timeout_ms

        self._lock = threading.Lock()
        self._proc: subprocess.Popen[bytes] | None = None
        self._sock: NngReqSocket | None = None
        self._socket_path: Path | None = None
        self._socket_url: str | None = None
        self._cancelled = threading.Event()
        self._interrupted = interrupted
        self._restart_count = 0

    @property
    def pid(self) -> int | None:
        proc = self._proc
        if proc is not None and proc.poll() is None:
            return proc.pid
        return None

    @property
    def socket_url(self) -> str | None:
        return self._socket_url

    @property
    def restart_count(self) -> int:
        return self._restart_count

    def is_running(self) -> bool:
        return self._proc is not None and self._proc.poll() is None

    def start(self, timeout_s: float = 6.0) -> None:
        with self._lock:
            self._cancelled.clear()
            self._start_locked(timeout_s=timeout_s)

    def _cleanup_socket_file(self) -> None:
        if self._socket_path is not None:
            try:
                with private_directory(self.runtime_dir) as fd:
                    name = self._socket_path.name
                    info = os.stat(name, dir_fd=fd, follow_symlinks=False)
                    if stat.S_ISSOCK(info.st_mode) and info.st_uid == os.getuid():
                        os.unlink(name, dir_fd=fd)
            except OSError:
                pass

    def _start_locked(self, timeout_s: float = 6.0) -> None:
        self._stop_locked()
        if self._stopping():
            raise MagpieError("Magpie startup cancelled")
        try:
            self._launch_locked(timeout_s)
        except OSError as exc:
            self._stop_locked()
            raise MagpieError(f"Magpie startup failed: {exc}") from exc
        except Exception:
            self._stop_locked()
            raise

    def _launch_locked(self, timeout_s: float) -> None:
        with private_directory(self.runtime_dir):
            pass

        token = f"{os.getpid()}-{secrets.token_hex(4)}"
        self._socket_path = self.runtime_dir / f"tempmon-magpie-{token}.ipc"
        self._socket_url = f"ipc://{self._socket_path}"

        cmd = [str(self.magpie_bin), "--addr", self._socket_url]
        if self.minimal_warmup:
            cmd.append("--minimal-warmup")

        env = os.environ.copy()
        env.setdefault("RUST_LOG", "warn")
        if "MC_MAGPIE_HW_DB" not in env:
            root = Path(__file__).resolve().parent.parent
            for hwdb_cand in (
                root / "share" / "hw.db",
                Path("/usr/share/tempmon/hw.db"),
            ):
                if hwdb_cand.is_file():
                    env["MC_MAGPIE_HW_DB"] = str(hwdb_cand)
                    break

        log.info("Starting Magpie: %s", " ".join(cmd))
        try:
            self._proc = subprocess.Popen(
                cmd,
                stdout=subprocess.DEVNULL,
                # Keep exit status and IPC diagnostics without an undrained pipe.
                stderr=subprocess.DEVNULL,
                start_new_session=True,
                env=env,
            )
        except OSError as exc:
            raise MagpieError(f"Cannot launch Magpie: {exc}") from exc

        # Wait for socket bind and dial
        deadline = time.monotonic() + timeout_s
        last_err: Exception | None = None
        while time.monotonic() < deadline:
            if self._stopping():
                raise MagpieError("Magpie startup cancelled")
            if self._proc.poll() is not None:
                raise MagpieError(f"Magpie exited during startup (rc={self._proc.returncode})")
            sock = None
            try:
                sock = NngReqSocket(recv_timeout_ms=self.recv_timeout_ms, send_timeout_ms=1500)
                sock.dial(self._socket_url)
                self._sock = sock
                return
            except NngError as exc:
                last_err = exc
            finally:
                if sock is not None and self._sock is not sock:
                    sock.close()
            self._cancelled.wait(0.05)

        raise MagpieError(f"Timed out connecting to Magpie at {self._socket_url}: {last_err}")

    def cancel(self) -> None:
        self._cancelled.set()

    def _stopping(self) -> bool:
        return self._cancelled.is_set() or self._interrupted()

    def stop(self) -> None:
        self.cancel()
        with self._lock:
            self._stop_locked()

    def _stop_locked(self) -> None:
        if self._sock is not None:
            try:
                self._sock.close()
            except Exception:
                pass
            self._sock = None

        proc = self._proc
        self._proc = None
        if proc is not None:
            if proc.poll() is None:
                try:
                    proc.terminate()
                    proc.wait(timeout=2.0)
                except subprocess.TimeoutExpired:
                    log.warning("Magpie pid=%d did not exit on SIGTERM, sending SIGKILL", proc.pid)
                    proc.kill()
                    try:
                        proc.wait(timeout=2.0)
                    except Exception:
                        pass
                except Exception:
                    pass

        self._cleanup_socket_file()
        self._socket_path = None
        self._socket_url = None

    def _ensure_connected_locked(self) -> NngReqSocket:
        if self._stopping():
            raise MagpieError("MagpieClient is stopped")
        if self._proc is None or self._proc.poll() is not None or self._sock is None:
            if self._proc is not None and self._proc.poll() is not None:
                log.warning(
                    "Magpie process died unexpectedly (rc=%s), restarting...",
                    self._proc.returncode,
                )
                self._restart_count += 1
            self._start_locked()
        assert self._sock is not None
        return self._sock

    def _send_request(self, req: ipc_pb2.Request) -> ipc_pb2.Response:
        payload = req.SerializeToString()
        # NNG counts the four-byte REQ0 request ID against the 4096-byte receive limit.
        if len(payload) + 4 > 4096:
            raise MagpieRefusal("Request exceeds telemetry limit")
        with self._lock:
            last_err: Exception | None = None
            for attempt in range(2):
                sock = self._ensure_connected_locked()
                try:
                    raw = sock.request(payload)
                    resp = ipc_pb2.Response()
                    resp.ParseFromString(raw)
                    if not resp.IsInitialized() or not resp.WhichOneof("body"):
                        raise MagpieError("Incomplete Magpie response")
                    if resp.WhichOneof("body") == "error":
                        raise MagpieRefusal(f"Magpie returned IPC error: {resp.error.message}")
                    return resp
                except MagpieRefusal:
                    raise
                except Exception as exc:
                    last_err = exc
                    log.warning("Magpie request attempt %d failed: %s", attempt + 1, exc)
                    self._stop_locked()
                    if attempt or self._stopping():
                        break
                    self._restart_count += 1
            raise MagpieError(f"Magpie IPC failed after retry: {last_err}")

    def get_cpu(self) -> cpu_pb2.Cpu:
        req = ipc_pb2.Request()
        req.get_cpu.SetInParent()
        resp = self._send_request(req)
        if resp.WhichOneof("body") != "cpu":
            raise MagpieError(f"Unexpected response body: {resp.WhichOneof('body')}")
        which = resp.cpu.WhichOneof("response")
        if which != "cpu":
            raise MagpieError(f"CPU error response: {which}")
        return resp.cpu.cpu

    def get_gpus(self) -> dict[str, gpus_pb2.Gpu]:
        req = ipc_pb2.Request()
        req.get_gpus.SetInParent()
        resp = self._send_request(req)
        if resp.WhichOneof("body") != "gpus":
            raise MagpieError(f"Unexpected response body: {resp.WhichOneof('body')}")
        which = resp.gpus.WhichOneof("response")
        if which != "gpus":
            raise MagpieError(f"GPUs error response: {which}")
        return dict(resp.gpus.gpus.gpus)

    def get_memory(self) -> memory_pb2.Memory:
        req = ipc_pb2.Request()
        req.get_memory.kind = memory_pb2.MemoryRequest.Kind.Memory
        resp = self._send_request(req)
        if resp.WhichOneof("body") != "memory":
            raise MagpieError(f"Unexpected response body: {resp.WhichOneof('body')}")
        which = resp.memory.WhichOneof("response")
        if which != "memory_info":
            raise MagpieError(f"Memory error response: {which}")
        return resp.memory.memory_info.memory

    def get_memory_devices(self) -> list[Any]:
        req = ipc_pb2.Request()
        req.get_memory.kind = memory_pb2.MemoryRequest.Kind.MemoryDevices
        resp = self._send_request(req)
        if resp.WhichOneof("body") != "memory":
            raise MagpieError(f"Unexpected response body: {resp.WhichOneof('body')}")
        which = resp.memory.WhichOneof("response")
        if which != "memory_info":
            return []
        return list(resp.memory.memory_info.memory_devices.devices)

    def get_disks(self) -> list[disks_pb2.Disk]:
        req = ipc_pb2.Request()
        req.get_disks.disks.SetInParent()
        resp = self._send_request(req)
        if resp.WhichOneof("body") != "disks":
            raise MagpieError(f"Unexpected response body: {resp.WhichOneof('body')}")
        which = resp.disks.WhichOneof("response")
        if which != "disks":
            raise MagpieError(f"Disks error response: {which}")
        return DiskBatch(resp.disks.disks)

    def get_disk_smart(self, disk_id: str, diskseq: int | None = None) -> disks_pb2.SmartData | None:
        req = ipc_pb2.Request()
        req.get_disks.smart.id = disk_id
        if diskseq is not None:
            req.get_disks.smart.diskseq = diskseq
        resp = self._send_request(req)
        if resp.WhichOneof("body") != "disks":
            raise MagpieError(f"Unexpected response body: {resp.WhichOneof('body')}")
        which = resp.disks.WhichOneof("response")
        if which != "smart":
            return None
        if resp.disks.smart.HasField("smart"):
            data = resp.disks.smart.smart
            if diskseq is not None and data.HasField("diskseq") and data.diskseq != diskseq:
                return None
            return data
        return None

    def get_fans(self) -> list[fan_pb2.Fan]:
        req = ipc_pb2.Request()
        req.get_fans.SetInParent()
        resp = self._send_request(req)
        if resp.WhichOneof("body") != "fans":
            raise MagpieError(f"Unexpected response body: {resp.WhichOneof('body')}")
        which = resp.fans.WhichOneof("response")
        if which != "fans":
            raise MagpieError(f"Fans error response: {which}")
        return list(resp.fans.fans.fans)

    def get_processes(self) -> dict[int, processes_pb2.Process]:
        req = ipc_pb2.Request()
        req.get_processes.process_map.SetInParent()
        resp = self._send_request(req)
        if resp.WhichOneof("body") != "processes":
            raise MagpieError(f"Unexpected response body: {resp.WhichOneof('body')}")
        which = resp.processes.WhichOneof("response")
        if which != "processes":
            raise MagpieError(f"Processes error response: {which}")
        return dict(resp.processes.processes.processes)
