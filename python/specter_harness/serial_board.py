"""The legacy firmware on a board, over the trace console of its serial line.

The board runs the module that tools/legacy_sim/gen_trace_board.py derives from
the simulator's tracer, so its console speaks the JSON lines of the simulator's
GUI channel, and four spike commands of its own:

  !wipe      erase the device's data and reboot: a fresh device, about 20 s
  !identity  what is installed: the firmware digest, the chip's ID, the build
  !status    sequence, screen and free heap
  !fb        the framebuffer of the panel, run-length coded in parts (capture())

The console is a pyserial URL in SPECTER_BOARD_CONSOLE, for instance
rfc2217://192.168.13.221:49877?ign_set_control for the ser2net of a bench
exporter.

Two properties of the board are handled here. Its sequence numbers restart at 1
with every reboot, so they are renumbered to run on. And it does not listen
until it has shown its first screen after a reset: a line sent earlier arrives
truncated, so nothing is sent before that screen.

The framebuffer dump is the FRAMEBUFFER text of the generator; its round trip
on the unix build of the firmware is tools/legacy_sim/test_fb_dump.py. The
parts of a dump stay out of the story trace and of the console log.
The Rust port of the firmware (rust/board) answers the same lines over the same
kind of console, from the first line after a reset, and boots in a few seconds;
its !identity names the board, the version and the legacy commit of its spec.
It also carries a request of the host, as the legacy's USB carrier brings it
(BoardUSB below).
"""

from __future__ import annotations

import base64
import json
import os
import queue
import threading
import time
from pathlib import Path
from typing import Callable

from PIL import Image

from .legacy_sim import GuiChannel


def decode_frame(header: dict, parts: dict[int, str]) -> bytes:
    """The framebuffer from the run-length coded parts: pitch * lines bytes, rows top to bottom.

    A record is n for a run of n pixels (1..254), or 255 followed by n - 1 as
    two little-endian bytes (255..65536); the bytes of the pixel follow.
    """
    bpp = header["bpp"]
    out = bytearray(header["pitch"] * header["lines"])
    pos = 0
    for number in sorted(parts):
        data = base64.b64decode("".join(parts[number].split()), validate=True)
        i = 0
        while i < len(data):
            n = data[i]
            i += 1
            if n == 255:
                n = 1 + data[i] + (data[i + 1] << 8)
                i += 2
            end = pos + n * bpp
            if n == 0 or i + bpp > len(data) or end > len(out):
                raise ValueError(f"framebuffer part {number}: bad record at byte {i - 1}")
            out[pos:end] = data[i:i + bpp] * n
            pos, i = end, i + bpp
    if pos != len(out):
        raise ValueError(f"the framebuffer parts decode to {pos} bytes, the header announces {len(out)}")
    return bytes(out)


def frame_to_image(header: dict, frame: bytes) -> Image.Image:
    """The panel's image of a dumped framebuffer: RGB, w by lines.

    A pixel is B, G, R, A in memory (ARGB8888). A pixel with alpha is shown
    over the background colour of the display controller, as on the panel.
    """
    bpp = header["bpp"]
    if bpp != 4:
        raise ValueError(f"pixel format {header['pf']} ({bpp} bytes per pixel): only ARGB8888 is rendered")
    size = (header["w"], header["lines"])
    rgba = Image.frombytes("RGBA", size, frame, "raw", "BGRA", header["pitch"], 1)
    if rgba.getchannel("A").getextrema()[0] == 255:
        return rgba.convert("RGB")
    bg = int(header["bg"], 16)
    background = Image.new("RGBA", size, ((bg >> 16) & 255, (bg >> 8) & 255, bg & 255, 255))
    return Image.alpha_composite(background, rgba).convert("RGB")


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
    """The GUI channel over the board's console; a reader thread keeps partial lines.

    `transport` is the port read and written (`read(size)`, `write(bytes)`, `flush()`,
    `close()`): the pyserial port of `url` by default, or the standard input and output of
    the loopback example (loopback.py), which is the same console without a board.
    """

    def __init__(self, url: str | None = None, timeout: float = 15.0, transport=None):
        self.url = url
        self.timeout = timeout
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self.lock = threading.Lock()
        self.lines: queue.Queue = queue.Queue()
        self.raw_log: list[bytes] = []
        self.events: queue.Queue = queue.Queue()
        # The answer of a request of the host and the acknowledgement of its command, kept
        # apart from `events`: a wait for a screen drops every line that is not a screen,
        # and the answer comes before the acknowledgement of the tap that ends the request.
        self.host_events: queue.Queue = queue.Queue()
        self.trace: list[dict] = []
        self._seq_base = 0
        self._seq_last = 0
        if transport is None:
            import serial

            # The timeout of the port is what an answer costs: a read of pyserial waits for every byte
            # it is asked for, or for the timeout. At half a second a command was answered half a
            # second late, however quickly the device had answered (IMP-050). At a hundredth a line is
            # in hand 10 ms after it came; one that comes in pieces is joined by _read_console, and the
            # reader looks at `stop` as often.
            transport = serial.serial_for_url(url, baudrate=115200, timeout=0.01)
        self.ser = transport
        self._thread = threading.Thread(target=_read_console, args=(self.ser, self._on_line, self._stop), daemon=True)
        self._thread.start()

    def detach(self) -> None:
        """Stop the reader of the port; the console keeps its events and its numbers. Called
        before the port closes, so that the reader never reads a descriptor another took."""
        self._stop.set()
        self._thread.join(timeout=2)

    def reattach(self, transport) -> None:
        """Read from another port under this console: the device that ended is started again
        behind it (the loopback after a wipe), and its screens are numbered after the last seen."""
        self.detach()
        self._stop = threading.Event()
        self.ser = transport
        self._thread = threading.Thread(target=_read_console, args=(self.ser, self._on_line, self._stop), daemon=True)
        self._thread.start()

    @property
    def last_seq(self) -> int:
        with self.lock:
            return max((e.get("seq", 0) for e in self.trace), default=0)

    def _on_line(self, line: bytes) -> None:
        text = line.strip()
        ev = None
        if text:
            if text.startswith(b"{"):
                try:
                    ev = json.loads(text)
                except ValueError:
                    ev = {"event": "protocol_error", "raw": text.decode("utf-8", "replace")}
            else:
                ev = {"event": "console", "text": text.decode("utf-8", "replace")}
        if ev is not None and ev.get("event") == "fb" and "part" in ev:
            self.events.put(ev)
            return
        self.raw_log.append(line)
        self.lines.put(line)
        if ev is None:
            return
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
        if ev.get("event") == "host" or (ev.get("event") == "ack" and ev.get("cmd") == "host"):
            self.host_events.put(ev)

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
    `before_response` is what taps: the device acknowledges the command when the request began
    (`ok`, it waits), and the answer is sent before the acknowledgement of the tap that finished
    the request. The answer is the `result` of the host event; a request the device acknowledges
    without one (refused, or another request waiting) is answered with empty bytes, and that
    acknowledgement is kept in `last_ack`. Both come through `host_events` of the console, which
    a wait for a screen in `before_response` cannot have dropped.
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
        while True:  # the answer of a request asked before is nothing of this one
            try:
                gui.host_events.get_nowait()
            except queue.Empty:
                break
        gui.send_line(json.dumps(cmd))
        if before_response is not None:
            before_response()
        self.last_ack = None
        waits_for_user = before_response is not None

        def done(ev: dict) -> bool:
            if ev.get("event") == "ack" and ev.get("cmd") == "host":
                self.last_ack = ev
                # the request began and waits: the answer is still to come
                return not (waits_for_user and ev.get("ok"))
            return ev.get("event") == "host"

        ev = self.board._wait(done, self.timeout, events=gui.host_events)
        if ev is None or ev.get("event") != "host":
            return b""
        return str(ev.get("result", "")).encode()


class SerialBoard:
    """The board behind its console; fresh means !wipe and the first screen of the rebooted board."""

    def __init__(self, url: str | None = None, fresh: bool = True, boot_timeout: float = 60.0,
                 log_path: Path | None = None, screenshots: bool = False):
        self.url = url or os.environ.get("SPECTER_BOARD_CONSOLE")
        self.fresh = fresh
        self.boot_timeout = boot_timeout
        self.log_path = log_path
        self.screenshots = screenshots
        self.gui: BoardConsole | None = None
        self.usb = BoardUSB(self)
        self.identity: dict | None = None
        self.boot_screen: dict | None = None
        self.boot_seconds: float | None = None
        self.dump: dict | None = None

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

    def _wait(self, done: Callable[[dict], bool], timeout: float, events: queue.Queue | None = None) -> dict | None:
        """The first event `done` accepts, from `events` (the console's by default); the events
        before it go back into the queue."""
        gui = self.gui
        events = gui.events if events is None else events
        deadline = time.monotonic() + timeout
        pending: list[dict] = []
        try:
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return None
                try:
                    ev = events.get(timeout=remaining)
                except queue.Empty:
                    return None
                if done(ev):
                    return ev
                pending.append(ev)
        finally:
            for ev in pending:
                events.put(ev)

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

    def framebuffer(self, timeout: float = 60.0) -> tuple[dict, dict[int, str], dict]:
        """Ask !fb and collect the dump: the header, the parts by number, the board's ack.

        The board shows nothing else meanwhile, so a part is expected at least
        every timeout seconds.
        """
        gui = self.gui
        gui.send_line("!fb")
        header: dict | None = None
        parts: dict[int, str] = {}
        pending: list[dict] = []
        deadline = time.monotonic() + timeout
        try:
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise TimeoutError(f"the board at {self.url} stopped sending the framebuffer "
                                       f"after {len(parts)} parts")
                try:
                    ev = gui.events.get(timeout=remaining)
                except queue.Empty:
                    raise TimeoutError(f"the board at {self.url} stopped sending the framebuffer "
                                       f"after {len(parts)} parts") from None
                if ev.get("event") == "fb":
                    if "part" in ev:
                        parts[ev["part"]] = ev["data"]
                    else:
                        header = ev
                    deadline = time.monotonic() + timeout
                elif ev.get("event") == "error":
                    raise RuntimeError(f"the board at {self.url} could not dump the framebuffer: {ev}")
                elif ev.get("event") == "ack" and str(ev.get("cmd", "")).lstrip("!") == "fb":
                    if not ev.get("ok"):
                        raise RuntimeError(f"the board at {self.url} rejected !fb: {ev.get('error')}")
                    break
                else:
                    pending.append(ev)
        finally:
            for other in pending:
                gui.events.put(other)
        if header is None:
            raise RuntimeError(f"the board at {self.url} sent no framebuffer header: {ev}")
        missing = sorted(set(range(1, ev["parts"] + 1)) - set(parts))
        if missing:
            raise RuntimeError(f"framebuffer parts missing from the dump of the board at {self.url}: {missing[:8]}")
        return header, parts, ev

    def capture(self, path: Path | str, timeout: float = 60.0) -> Path:
        """The screen of the panel as a PNG: one framebuffer dump over the console.

        self.dump keeps the ack of the board (parts, runs, bytes, ms) with the header under "frame".
        """
        header, parts, ack = self.framebuffer(timeout)
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        frame_to_image(header, decode_frame(header, parts)).save(path)
        self.dump = dict(ack, frame=header)
        return path

    def stop(self) -> None:
        if self.gui is not None:
            if self.log_path is not None:
                Path(self.log_path).parent.mkdir(parents=True, exist_ok=True)
                Path(self.log_path).write_bytes(b"".join(line + b"\n" for line in self.gui.raw_log))
            self.gui.close()
            self.gui = None
