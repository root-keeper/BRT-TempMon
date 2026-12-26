"""Minimal ctypes wrapper for system libnng 1.x/2.x (NNG REQ0 socket over IPC)."""

from __future__ import annotations

import atexit
import ctypes
import ctypes.util


class NngSocket(ctypes.Structure):
    """Mirror of C `typedef struct { uint32_t id; } nng_socket;`."""

    _fields_ = [("id", ctypes.c_uint32)]


NNG_OPT_RECVTIMEO = b"recv-timeout"
NNG_OPT_SENDTIMEO = b"send-timeout"


class NngError(RuntimeError):
    """Raised when an NNG C call returns a non-zero status code."""

    def __init__(self, op: str, code: int, message: str) -> None:
        self.op = op
        self.code = code
        super().__init__(f"{op} failed ({code}): {message}")


def _load_libnng() -> ctypes.CDLL:
    candidates = [
        "libnng.so.2",
        "libnng.so.1",
        ctypes.util.find_library("nng"),
        "libnng.so",
    ]
    for name in candidates:
        if not name:
            continue
        try:
            lib = ctypes.CDLL(name)
            return lib
        except OSError:
            continue
    raise OSError("Unable to load libnng.so.2 or libnng.so.1")


class _LibNng:
    def __init__(self) -> None:
        lib = _load_libnng()
        self._lib = lib

        self.nng_strerror = lib.nng_strerror
        self.nng_strerror.argtypes = [ctypes.c_int]
        self.nng_strerror.restype = ctypes.c_char_p

        self.nng_req0_open = lib.nng_req0_open
        self.nng_req0_open.argtypes = [ctypes.POINTER(NngSocket)]
        self.nng_req0_open.restype = ctypes.c_int

        self.nng_close = getattr(lib, "nng_socket_close", None) or lib.nng_close
        self.nng_close.argtypes = [NngSocket]
        self.nng_close.restype = ctypes.c_int

        self.nng_dial = lib.nng_dial
        self.nng_dial.argtypes = [NngSocket, ctypes.c_char_p, ctypes.c_void_p, ctypes.c_int]
        self.nng_dial.restype = ctypes.c_int

        # libnng 1.x provides nng_socket_set_ms (or legacy nng_setopt_ms)
        set_ms = getattr(lib, "nng_socket_set_ms", None) or lib.nng_setopt_ms
        self.nng_socket_set_ms = set_ms
        self.nng_socket_set_ms.argtypes = [NngSocket, ctypes.c_char_p, ctypes.c_int32]
        self.nng_socket_set_ms.restype = ctypes.c_int

        self.set_size = getattr(lib, "nng_socket_set_size", None) or lib.nng_setopt_size
        self.set_size.argtypes = [NngSocket, ctypes.c_char_p, ctypes.c_size_t]
        self.set_size.restype = ctypes.c_int

        self.nng_send = lib.nng_send
        self.nng_send.argtypes = [NngSocket, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_int]
        self.nng_send.restype = ctypes.c_int

        # NNG 2 removed NNG_FLAG_ALLOC. Message ownership is explicit on both ABIs.
        self.nng_recvmsg = lib.nng_recvmsg
        self.nng_recvmsg.argtypes = [NngSocket, ctypes.POINTER(ctypes.c_void_p), ctypes.c_int]
        self.nng_recvmsg.restype = ctypes.c_int
        self.nng_msg_body = lib.nng_msg_body
        self.nng_msg_body.argtypes = [ctypes.c_void_p]
        self.nng_msg_body.restype = ctypes.c_void_p
        self.nng_msg_len = lib.nng_msg_len
        self.nng_msg_len.argtypes = [ctypes.c_void_p]
        self.nng_msg_len.restype = ctypes.c_size_t
        self.nng_msg_free = lib.nng_msg_free
        self.nng_msg_free.argtypes = [ctypes.c_void_p]
        self.nng_msg_free.restype = None

        if hasattr(lib, "nng_init"):
            lib.nng_init.argtypes = [ctypes.c_void_p]
            lib.nng_init.restype = ctypes.c_int
            lib.nng_fini.argtypes = []
            lib.nng_fini.restype = None
            rc = lib.nng_init(None)
            if rc:
                raise NngError("nng_init", rc, self.strerror(rc))
            atexit.register(lib.nng_fini)

    def strerror(self, code: int) -> str:
        raw = self.nng_strerror(code)
        return raw.decode("utf-8", errors="replace") if raw else f"errno {code}"


_NNG: _LibNng | None = None


def _nng() -> _LibNng:
    global _NNG
    if _NNG is None:
        _NNG = _LibNng()
    return _NNG


class NngReqSocket:
    """Thread-affine NNG REQ0 client socket."""

    def __init__(self, recv_timeout_ms: int = 2000, send_timeout_ms: int = 2000) -> None:
        nng = _nng()
        sock = NngSocket(0)
        rc = nng.nng_req0_open(ctypes.byref(sock))
        if rc != 0:
            raise NngError("nng_req0_open", rc, nng.strerror(rc))
        self._sock = sock
        self._closed = False

        # Leave room for full process maps and multiple GPU process lists.
        rc = nng.set_size(sock, b"recv-size-max", 16 * 1024 * 1024)
        if rc:
            self.close()
            raise NngError("nng_socket_set_size", rc, nng.strerror(rc))

        for opt, ms in (
            (NNG_OPT_RECVTIMEO, recv_timeout_ms),
            (NNG_OPT_SENDTIMEO, send_timeout_ms),
        ):
            rc = nng.nng_socket_set_ms(self._sock, opt, int(ms))
            if rc != 0:
                self.close()
                raise NngError("nng_socket_set_ms", rc, nng.strerror(rc))

    def dial(self, url: str) -> None:
        nng = _nng()
        rc = nng.nng_dial(self._sock, url.encode("utf-8"), None, 0)
        if rc != 0:
            raise NngError("nng_dial", rc, nng.strerror(rc))

    def request(self, payload: bytes) -> bytes:
        """Send a serialized request and receive the full reply bytes."""
        if self._closed:
            raise NngError("nng_send", -1, "Socket is closed")
        nng = _nng()

        buf = ctypes.create_string_buffer(payload, len(payload))
        rc = nng.nng_send(self._sock, ctypes.cast(buf, ctypes.c_void_p), len(payload), 0)
        if rc != 0:
            raise NngError("nng_send", rc, nng.strerror(rc))

        msg = ctypes.c_void_p()
        rc = nng.nng_recvmsg(self._sock, ctypes.byref(msg), 0)
        if rc != 0:
            raise NngError("nng_recvmsg", rc, nng.strerror(rc))
        try:
            size = nng.nng_msg_len(msg)
            return ctypes.string_at(nng.nng_msg_body(msg), size) if size else b""
        finally:
            nng.nng_msg_free(msg)

    def close(self) -> None:
        if not self._closed and self._sock.id != 0:
            try:
                _nng().nng_close(self._sock)
            finally:
                self._sock = NngSocket(0)
                self._closed = True

    def __enter__(self) -> "NngReqSocket":
        return self

    def __exit__(self, *_: object) -> None:
        self.close()
