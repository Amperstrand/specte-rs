"""Lifecycle and channels for the legacy MicroPython simulator.

The simulator binary (bin/micropython_unix) must already be built in the
legacy tree. This module launches it with tools/legacy_sim/trace_sim.py as the
entry point and connects its three TCP channels:

  8787  GUI  - UI-snapshot JSON lines (TraceGUI)
  8789  USB  - host protocol (USBHost: request line -> ACK -> response line)
  22849 QR   - scanner emulation (QRHost uart)

Port 8787 is also used by unrelated services on shared hosts. When it is taken,
run the whole test process inside a network namespace (tools/netns-exec).
"""

from __future__ import annotations

import json
import os
import queue
import shutil
import socket
import subprocess
import tempfile
import sys
import threading
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
TRACE_SIM = REPO / "tools" / "legacy_sim" / "trace_sim.py"

GUI_PORT = 8787
USB_PORT = 8789
QR_PORT = 22849


def default_legacy_root() -> Path:
    env = os.environ.get("SPECTER_LEGACY_ROOT")
    if env:
        return Path(env)
    return Path("/root/src/specter-diy")


def port_free(port: int) -> bool:
    with socket.socket() as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind(("0.0.0.0", port))
            return True
        except OSError:
            return False


def _recv_lines(sock: socket.socket, on_line, stop: threading.Event) -> None:
    sock.settimeout(0.5)
    buf = b""
    while not stop.is_set():
        try:
            chunk = sock.recv(65536)
        except socket.timeout:
            continue
        except OSError:
            break
        if not chunk:
            break
        buf += chunk
        while b"\n" in buf:
            line, buf = buf.split(b"\n", 1)
            on_line(line)


class LineChannel:
    """A TCP channel that delivers newline-terminated lines to a reader thread."""

    def __init__(self, port: int, host: str = "127.0.0.1", timeout: float = 15.0):
        self.sock = socket.create_connection((host, port), timeout=5)
        self.sock.settimeout(None)
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self.lines: queue.Queue = queue.Queue()
        self.raw_log: list[bytes] = []
        self._thread = threading.Thread(target=_recv_lines, args=(self.sock, self._on_line, self._stop), daemon=True)
        self._thread.start()
        self.timeout = timeout

    def _on_line(self, line: bytes) -> None:
        self.raw_log.append(line)
        self.lines.put(line)

    def send_line(self, data: bytes | str) -> None:
        if isinstance(data, str):
            data = data.encode()
        with self._lock:
            self.sock.sendall(data + b"\r\n")

    def read_line(self, timeout: float | None = None) -> bytes:
        return self.lines.get(timeout=timeout or self.timeout)

    def try_read_line(self, timeout: float) -> bytes | None:
        try:
            return self.lines.get(timeout=timeout)
        except queue.Empty:
            return None

    def close(self) -> None:
        self._stop.set()
        try:
            self.sock.close()
        except OSError:
            pass


class GuiChannel(LineChannel):
    """Parses UI-snapshot events; legacy class-name lines are kept as events too."""

    def __init__(self, port: int = GUI_PORT):
        super().__init__(port)
        self.events: queue.Queue = queue.Queue()
        self.trace: list[dict] = []
        self.lock = threading.Lock()

    def _on_line(self, line: bytes) -> None:
        super()._on_line(line)
        line = line.strip()
        if not line:
            return
        if line.startswith(b"{"):
            try:
                ev = json.loads(line)
            except ValueError:
                ev = {"event": "protocol_error", "raw": line.decode("utf-8", "replace")}
        else:
            # the legacy TCPGUI prints the bare class name before every load;
            # it carries no content, keep it out of the screen event stream
            ev = {"event": "legacy_name", "screen": line.decode("utf-8", "replace"), "legacy_name_only": True}
        with self.lock:
            self.trace.append(ev)
        self.events.put(ev)

    def next_event(self, timeout: float | None = None) -> dict | None:
        try:
            return self.events.get(timeout=timeout or self.timeout)
        except queue.Empty:
            return None

    def wait_screen(self, predicate=None, timeout: float | None = None, after_seq: int | None = None) -> dict | None:
        """Consume events until a screen event satisfies predicate and has seq > after_seq."""
        deadline = time.monotonic() + (timeout or self.timeout)
        skipped: list[dict] = []
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return None
            try:
                ev = self.events.get(timeout=remaining)
            except queue.Empty:
                return None
            if ev.get("event") != "screen":
                continue
            if after_seq is not None and ev.get("seq", 0) <= after_seq:
                continue
            if predicate is None or predicate(ev):
                for s in skipped:
                    self.events.put(s)
                return ev
            skipped.append(ev)

    def command(self, cmd: dict, timeout: float = 10.0) -> dict:
        """Send a JSON command and wait for its ack."""
        self.send_line(json.dumps(cmd))
        deadline = time.monotonic() + timeout
        pending: list[dict] = []
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError(f"no ack for command {cmd}")
            try:
                ev = self.events.get(timeout=remaining)
            except queue.Empty:
                raise TimeoutError(f"no ack for command {cmd}")
            if ev.get("event") == "ack" and ev.get("cmd") == cmd.get("cmd"):
                for p in pending:
                    self.events.put(p)
                return ev
            pending.append(ev)


class UsbChannel(LineChannel):
    """USBHost protocol: request line -> 'ACK' -> response line (or 'error: ...')."""

    def __init__(self, port: int = USB_PORT):
        super().__init__(port)
        self.request_lock = threading.Lock()

    def query(self, data: str | bytes, before_response=None) -> bytes:
        """Send one host request and return the device response.

        before_response: optional callable invoked after the ACK (used to confirm
        prompts on the GUI channel while the request is being processed).
        """
        if isinstance(data, str):
            data = data.encode()
        with self.request_lock:
            self.send_line(data)
            line = self.read_line()
            deadline = time.monotonic()
            while line is not None and line.strip() != b"ACK":
                line = self.read_line()
            if line is None:
                raise TimeoutError("device did not ACK the USB request")
            if before_response is not None:
                before_response()
            resp = self.read_line(timeout=60)
            if resp is None:
                raise TimeoutError("device sent no USB response")
            return resp.strip()


class LazyUsbChannel:
    """Connects to the simulator's USB port on first use (see LegacySim.start)."""

    def __init__(self, sim: "LegacySim", timeout: float = 60.0):
        self._sim = sim
        self._chan: UsbChannel | None = None
        self._timeout = timeout

    @property
    def connected(self) -> bool:
        return self._chan is not None

    def ensure(self) -> UsbChannel:
        if self._chan is None:
            self._sim._wait_port(self._sim.usb_port, timeout=self._timeout)
            self._chan = UsbChannel(self._sim.usb_port)
        return self._chan

    def query(self, data: str | bytes, before_response=None) -> bytes:
        return self.ensure().query(data, before_response=before_response)

    def close(self) -> None:
        if self._chan is not None:
            self._chan.close()


class XvfbDisplay:
    """A private X server the size of the panel, for pixel captures."""

    def __init__(self, width: int = 480, height: int = 800):
        self.width, self.height = width, height
        num = 200 + (os.getpid() % 80)
        self.display = f":{num}"
        self.proc: subprocess.Popen | None = None

    def __enter__(self):
        for attempt in range(20):
            try:
                self.proc = subprocess.Popen(
                    ["Xvfb", self.display, "-screen", "0", f"{self.width}x{self.height}x24", "-nolisten", "tcp"],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                time.sleep(0.8)
                if self.proc.poll() is None:
                    return self
            except FileNotFoundError as e:
                raise RuntimeError("Xvfb is required for screenshots (apt install xvfb)") from e
            num = int(self.display[1:]) + 1
            self.display = f":{num}"
        raise RuntimeError("could not start Xvfb")

    def __exit__(self, *exc):
        if self.proc is not None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.proc.kill()

    def capture(self, path: Path) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["import", "-display", self.display, "-window", "root", str(path)], check=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return path


class LegacySim:
    """Context manager: launch the legacy simulator with the trace GUI, connect channels."""

    def __init__(self, legacy_root: Path | str | None = None, network: str = "regtest", fresh: bool = True,
                 screenshots: bool = False, log_path: Path | None = None, gui_port: int = GUI_PORT):
        self.legacy_root = Path(legacy_root) if legacy_root else default_legacy_root()
        self.network = network
        self.fresh = fresh
        self.screenshots = screenshots
        self.gui_port = gui_port
        self.usb_port = gui_port + 2
        self.qr_port = 22849
        self.log_path = log_path
        self._workdir: Path | None = None
        self.proc: subprocess.Popen | None = None
        self.xvfb: XvfbDisplay | None = None
        self.gui: GuiChannel | None = None
        self.usb: UsbChannel | LazyUsbChannel | None = None
        self.qr: LineChannel | None = None
        self._log = None

    @property
    def shared_cwd(self) -> Path:
        """The legacy integration directory: its fs/ is the device storage."""
        return self.legacy_root / "test" / "integration"

    @property
    def cwd(self) -> Path:
        """Private working directory of THIS simulator (falls back to the shared one
        before start()). Two simulators must never share fs/: a fresh boot of one
        would wipe the storage of the other, whatever network namespace it runs in."""
        return self._workdir or self.shared_cwd

    def __enter__(self) -> "LegacySim":
        self.start()
        return self

    def __exit__(self, *exc):
        self.stop()

    def start(self) -> None:
        mp = self.legacy_root / "bin" / "micropython_unix"
        if not mp.exists():
            raise RuntimeError(f"legacy simulator binary missing: {mp} (build it in {self.legacy_root})")
        if not TRACE_SIM.exists():
            raise RuntimeError(f"trace launcher missing: {TRACE_SIM}")
        if not port_free(self.gui_port):
            raise RuntimeError(
                f"TCP port {self.gui_port} is in use; the simulator needs it. Run the test process inside a "
                f"network namespace (tools/netns-exec <command>) or free the port.")
        # own working directory: the firmware stores everything below fs/ relative to cwd
        self._workdir = Path(tempfile.mkdtemp(prefix="specter-sim-"))
        shared_fs = self.shared_cwd / "fs"
        if not self.fresh and shared_fs.is_dir():
            shutil.copytree(shared_fs, self._workdir / "fs")  # keep the persisted device state
        env = dict(os.environ, SPECTER_LEGACY_ROOT=str(self.legacy_root), SPECTER_NETWORK=self.network)
        if self.screenshots:
            self.xvfb = XvfbDisplay()
            self.xvfb.__enter__()
            env.update(SDL_VIDEODRIVER="x11", SDL_AUDIODRIVER="dummy", DISPLAY=self.xvfb.display)
        else:
            env.update(SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy")
        self._log = open(self.log_path, "wb") if self.log_path else subprocess.DEVNULL
        cmd = [str(mp), str(TRACE_SIM)]
        try:
            self.proc = subprocess.Popen(cmd, cwd=str(self.cwd), env=env, stdout=self._log,
                                         stderr=subprocess.STDOUT, start_new_session=True)
        except Exception:
            if self.xvfb is not None:
                self.xvfb.__exit__()
            raise
        self._wait_port(self.gui_port)
        self.gui = GuiChannel(self.gui_port)
        # The USB port (8789) is only opened by the legacy firmware once the
        # USB host is enabled, which happens when the MAIN MENU is reached
        # (USBHost has no button, so Specter.mainmenu enables it). Before
        # that (PIN screen, recovery phrase) the port does not exist, so the
        # USB channel is connected lazily on first use.
        self.usb = LazyUsbChannel(self)
        try:
            self._wait_port(self.qr_port, timeout=3)
            self.qr = LineChannel(self.qr_port)
        except TimeoutError:
            self.qr = None

    def _wait_port(self, port: int, timeout: float = 20.0) -> None:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if self.proc is not None and self.proc.poll() is not None:
                tail = ""
                if self._log not in (None, subprocess.DEVNULL):
                    try:
                        self._log.flush()
                        tail = Path(self.log_path).read_text(errors="replace")[-1500:]
                    except Exception:
                        tail = ""
                raise RuntimeError(f"legacy simulator exited with code {self.proc.returncode}\n{tail}")
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=1):
                    return
            except OSError:
                time.sleep(0.1)
        raise TimeoutError(f"simulator did not open TCP port {port}")

    def stop(self) -> None:
        if self.gui is not None:
            try:
                self.gui.send_line("quit")
            except Exception:
                pass
        time.sleep(0.3)
        for ch in (self.gui, self.usb, self.qr):
            if ch is not None:
                ch.close()
        if self.proc is not None:
            try:
                os.killpg(os.getpgid(self.proc.pid), 15)
            except ProcessLookupError:
                pass
            try:
                self.proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                try:
                    os.killpg(os.getpgid(self.proc.pid), 9)
                except ProcessLookupError:
                    pass
                self.proc.wait()
        if self._log not in (None, subprocess.DEVNULL):
            self._log.close()
        if self.xvfb is not None:
            self.xvfb.__exit__()
            self.xvfb = None
        if self._workdir is not None and not os.environ.get("SPECTER_SIM_KEEP"):
            shutil.rmtree(self._workdir, ignore_errors=True)
            self._workdir = None

    def capture(self, path: Path) -> Path:
        if self.xvfb is None:
            raise RuntimeError("simulator was started without screenshots=True")
        time.sleep(0.25)  # let the LVGL refresh loop flush
        return self.xvfb.capture(path)
