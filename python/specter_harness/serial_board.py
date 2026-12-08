"""The legacy firmware on a board, over the trace console of its serial line.

The board runs the module that tools/legacy_sim/gen_trace_board.py derives from
the simulator's tracer, so its console speaks the JSON lines of the simulator's
GUI channel, and three spike commands of its own:

  !wipe      erase the device's data and reboot: a fresh device, about 20 s
  !identity  what is installed: the firmware digest, the chip's ID, the build
  !status    sequence, screen and free heap

The console is a pyserial URL in SPECTER_BOARD_CONSOLE, for instance
rfc2217://192.168.13.221:49877?ign_set_control for the ser2net of a bench
exporter.

Two properties of the board are handled here. Its sequence numbers restart at 1
with every reboot, so they are renumbered to run on. And it does not listen
until it has shown its first screen after a reset: a line sent earlier arrives
truncated, so nothing is sent before that screen.

The Rust port of the firmware (rust/board) answers the same lines over the same
kind of console, from the first line after a reset, and boots in a few seconds;
its !identity names the board, the version and the legacy commit of its spec.
It also carries a request of the host, as the legacy's USB carrier brings it
(BoardUSB below).
"""

from __future__ import annotations

import json
import os
import queue
import threading
import time
from pathlib import Path
from typing import Callable

from .legacy_sim import GuiChannel


def _read_console(ser, on_line, stop: threading.Event) -> None:
    buf = b""
    while not stop.is_set():
        try:
            chunk = ser.read(4096)
        except (OSError, AttributeError):
            break  # the port was closed under the reader (a closed socket keeps no socket)
        buf += chunk
        while b"\n" in buf:
            line, buf = buf.split(b"\n", 1)
            on_line(line)


class BoardConsole(GuiChannel):
    """The GUI channel over the board's console; a reader thread keeps partial lines."""

    def __init__(self, url: str, timeout: float = 15.0):
        import serial

        self.url = url
        self.ser = serial.serial_for_url(url, baudrate=115200, timeout=0.5)
        self.timeout = timeout
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self.lock = threading.Lock()
        self.lines: queue.Queue = queue.Queue()
        self.raw_log: list[bytes] = []
        self.events: queue.Queue = queue.Queue()
        self.trace: list[dict] = []
        self._seq_base = 0
        self._seq_last = 0
        self._thread = threading.Thread(target=_read_console, args=(self.ser, self._on_line, self._stop), daemon=True)
        self._thread.start()

    @property
    def last_seq(self) -> int:
        with self.lock:
            return max((e.get("seq", 0) for e in self.trace), default=0)

    def _on_line(self, line: bytes) -> None:
        self.raw_log.append(line)
        self.lines.put(line)
        line = line.strip()
        if not line:
            return
        if not line.startswith(b"{"):
            ev = {"event": "console", "text": line.decode("utf-8", "replace")}
        else:
            try:
                ev = json.loads(line)
            except ValueError:
                ev = {"event": "protocol_error", "raw": line.decode("utf-8", "replace")}
        if "seq" in ev:
            seq = ev["seq"] + self._seq_base
            if seq <= self._seq_last:
                self._seq_base += self._seq_last
                seq = ev["seq"] + self._seq_base
            self._seq_last = seq
            ev["seq"] = seq
        with self.lock:
            self.trace.append(ev)
        self.events.put(ev)

    def send_line(self, data: bytes | str) -> None:
        if isinstance(data, str):
            data = data.encode()
        with self._lock:
            self.ser.write(data + b"\n")
            self.ser.flush()

    def close(self) -> None:
        self._stop.set()
        try:
            self.ser.close()
        except OSError:
            pass


class BoardUSB:
    """A request of the host, on the console of the Rust port of the firmware.

    The device's line is {"cmd":"host","request":..,"confirm":..}. With a label the request is
    driven to its end by tapping that label on every screen of it, as the stories do, and every
    screen on the way is sent. Without one the request waits for the user on the panel, and
    `before_response` is what taps; the answer is sent before the acknowledgement of the tap
    that finished the request. The answer is the `result` of the host event; a request the
    device acknowledges without one (refused, or another request waiting) is answered with
    empty bytes, and that acknowledgement is kept in `last_ack`.
    """

    def __init__(self, board: "SerialBoard", label: str = "Confirm", timeout: float = 60.0):
        self.board = board
        self.label = label
        self.timeout = timeout
        self.last_ack: dict | None = None

    def query(self, data: str | bytes, before_response=None) -> bytes:
        gui = self.board.gui
        request = data.decode("utf-8", "replace") if isinstance(data, bytes) else data
        cmd = {"cmd": "host", "request": request}
        if before_response is None:
            cmd["confirm"] = self.label
        gui.send_line(json.dumps(cmd))
        if before_response is not None:
            before_response()
        self.last_ack = None

        def done(ev: dict) -> bool:
            if ev.get("event") == "ack" and ev.get("cmd") == "host":
                self.last_ack = ev
                return True
            return ev.get("event") == "host"

        ev = self.board._wait(done, self.timeout)
        if ev is None or ev.get("event") != "host":
            return b""
        return str(ev.get("result", "")).encode()


class SerialBoard:
    """The board behind its console; fresh means !wipe and the first screen of the rebooted board."""

    def __init__(self, url: str | None = None, fresh: bool = True, boot_timeout: float = 60.0,
                 log_path: Path | None = None):
        self.url = url or os.environ.get("SPECTER_BOARD_CONSOLE")
        self.fresh = fresh
        self.boot_timeout = boot_timeout
        self.log_path = log_path
        self.gui: BoardConsole | None = None
        self.usb = BoardUSB(self)
        self.identity: dict | None = None
        self.boot_screen: dict | None = None
        self.boot_seconds: float | None = None

    def start(self) -> None:
        if not self.url:
            raise RuntimeError("no console: set SPECTER_BOARD_CONSOLE to a pyserial URL, e.g. rfc2217://host:port")
        self.gui = BoardConsole(self.url)
        try:
            if self.fresh:
                self.wipe()
            else:
                self.status()
        except Exception:
            self.stop()
            raise

    def _ask(self, line: str, done: Callable[[dict], bool], timeout: float) -> dict | None:
        self.gui.send_line(line)
        return self._wait(done, timeout)

    def _wait(self, done: Callable[[dict], bool], timeout: float) -> dict | None:
        """The first event `done` accepts; the events before it go back into the queue."""
        gui = self.gui
        deadline = time.monotonic() + timeout
        pending: list[dict] = []
        try:
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return None
                try:
                    ev = gui.events.get(timeout=remaining)
                except queue.Empty:
                    return None
                if done(ev):
                    return ev
                pending.append(ev)
        finally:
            for ev in pending:
                gui.events.put(ev)

    def wipe(self) -> dict:
        """A fresh device: !wipe, then the first screen the rebooted board shows."""
        gui = self.gui
        t0 = time.monotonic()
        # The marker is taken before !wipe goes out, not after its answer: the reader keeps
        # counting while _ask returns, and a board that boots in a few seconds has shown its
        # first screen by then, which a marker taken afterwards would already include.
        marker = gui.last_seq
        if self._ask("!wipe", lambda ev: ev.get("wiping") is True, 20.0) is None:
            raise RuntimeError(f"the board at {self.url} did not answer !wipe")
        first = gui.wait_screen(None, timeout=self.boot_timeout, after_seq=marker)
        if first is None:
            raise TimeoutError(f"no screen within {self.boot_timeout:.0f} s after !wipe")
        self.boot_seconds = time.monotonic() - t0
        self.boot_screen = first
        return first

    def status(self) -> dict:
        """Ask !status until the board answers."""
        deadline = time.monotonic() + self.boot_timeout
        while True:
            ev = self._ask("!status", lambda ev: ev.get("event") == "status", 3.0)
            if ev is not None:
                return ev
            if time.monotonic() > deadline:
                raise TimeoutError(f"the board at {self.url} does not answer !status")
            time.sleep(1.0)

    def read_identity(self, timeout: float = 30.0) -> dict:
        ev = self._ask("!identity", lambda ev: ev.get("event") == "identity", timeout)
        if ev is None:
            raise TimeoutError(f"the board at {self.url} does not answer !identity")
        self.identity = ev
        return ev

    def stop(self) -> None:
        if self.gui is not None:
            if self.log_path is not None:
                Path(self.log_path).parent.mkdir(parents=True, exist_ok=True)
                Path(self.log_path).write_bytes(b"".join(line + b"\n" for line in self.gui.raw_log))
            self.gui.close()
            self.gui = None
