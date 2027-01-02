"""Lifecycle and channels for the legacy MicroPython simulator.

The simulator binary (bin/micropython_unix) must already be built in the
legacy tree. This module launches it with tools/legacy_sim/trace_sim.py as the
entry point and connects its three TCP channels:

  8787  GUI  - UI-snapshot JSON lines (TraceGUI)
  8789  USB  - host protocol (USBHost: request line -> ACK -> response line)
  22849 QR   - scanner emulation (QRHost uart)

Port 8787 is also used by unrelated services on shared hosts. When it is taken,
run the whole test process inside a network namespace (tools/netns-exec).

The first command a simulator is given, the identity start() asks, may be slow to be acked on a
loaded host: it waits FIRST_IDENTITY_SECONDS (sixty) and the log says how long the ack took;
nothing is asked again. Every other command waits ACK_SECONDS (ten): the device is up.

The code the simulator runs. By default (code="frozen", or SPECTER_LEGACY_CODE=frozen)
the application is loaded from the bytecode that bin/mpy-cross froze into the unix binary
at build time: the compiler that makes the board's image. A simulator that compiles the
source tree at run time is the board's equal only where no behaviour depends on the compiler,
and at least one does: the order of an OrderedDict built from a dict literal. code="source"
compiles the tree of the legacy root at run time instead, as the simulator did before.

With code="frozen" a simulator is refused whose binary carries no frozen application, and one
that is older than a file its build freezes (identity() records what it runs, and the commit the
binary names): it would stand in for another build. A variable MICROPYPATH in the environment
never reaches the simulator.

SPECTER_LEGACY_BOOT=<boot.py of the device> (opt-in) gives the platform module what that file
injects on the device: the version, whether the bootloader is locked, the build type. The
simulator has no boot.py and reports a version of its own.

SPECTER_LEGACY_SD=absent (opt-in) takes the card out of the simulator, as the bench board has
none: the application sees a card that is not present, identity() says so under "sd", and a run
ends a story as skipped before its first step that needs a card, as it does on that board.
"""

from __future__ import annotations

import hashlib
import json
import logging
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
CODES = ("frozen", "source")
FROZEN_SOURCES = ("src", "f469-disco/libs", "manifests")
ACK_SECONDS = 10.0
FIRST_IDENTITY_SECONDS = 60.0

log = logging.getLogger(__name__)


def default_legacy_root() -> Path:
    env = os.environ.get("SPECTER_LEGACY_ROOT")
    if env:
        return Path(env)
    return Path("/root/src/specter-diy")


def default_code() -> str:
    return os.environ.get("SPECTER_LEGACY_CODE", "frozen")


def _git(root: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True)


def newer_sources(root: Path, built: float) -> list[str]:
    """Files of the tree that the unix build freezes and that are newer than `built`, newest first."""
    out = []
    for name in FROZEN_SOURCES:
        base = root / name
        if base.is_dir():
            out += [p for p in base.rglob("*.py") if p.stat().st_mtime > built]
    return sorted((str(p.relative_to(root)) for p in out), key=lambda n: (root / n).stat().st_mtime, reverse=True)


def tree_state(root: Path, built: float | None = None) -> dict:
    """The source tree of the legacy root: its head, whether src/ has uncommitted changes, and,
    given the time its simulator binary was built, whether that binary is older than a file the
    unix build freezes ("frozen": current or stale).

    Every make re-freezes the application, so a binary older than a source file does not run
    that file, and one that is newer was built from what the tree holds, committed or not. A
    tree without git gives unknown for head and src."""
    head = _git(root, "rev-parse", "--short=12", "HEAD")
    out = {"head": head.stdout.strip() if head.returncode == 0 else None,
           "src": "unknown" if head.returncode != 0 else
           ("modified" if _git(root, "status", "--porcelain", "--", "src").stdout.strip() else "clean")}
    if built is not None:
        out["frozen"] = "stale" if newer_sources(root, built) else "current"
    return out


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
        # before the reader starts (LineChannel starts it): a peer that speaks at once on
        # connecting — the browser build's bridge, which keeps the device's first lines for
        # the channel — must find the queue, the trace and the lock already there
        self.events: queue.Queue = queue.Queue()
        self.trace: list[dict] = []
        self.lock = threading.Lock()
        super().__init__(port)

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
        deadline = time.monotonic() + (self.timeout if timeout is None else timeout)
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

    def command(self, cmd: dict, timeout: float = ACK_SECONDS) -> dict:
        """Send a JSON command and wait for its ack.

        A command given more than ACK_SECONDS is the first identity of a simulator that has just
        started (LegacySim.identity): how long its ack took is logged here, and nothing is retried."""
        self.send_line(json.dumps(cmd))
        began = time.monotonic()
        deadline = began + timeout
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
                if timeout > ACK_SECONDS:
                    log.info(f"the simulator answered {cmd} {time.monotonic() - began:.2f} s after it was asked "
                             f"(bound {timeout:.0f} s)")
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
                 screenshots: bool = False, log_path: Path | None = None, gui_port: int = GUI_PORT,
                 code: str | None = None):
        self.legacy_root = Path(legacy_root) if legacy_root else default_legacy_root()
        self.network = network
        self.fresh = fresh
        self.screenshots = screenshots
        self.gui_port = gui_port
        self.usb_port = gui_port + 2
        self.qr_port = 22849
        self.log_path = log_path
        self.code = code or default_code()
        if self.code not in CODES:
            raise ValueError(f"unknown code {self.code!r} for the simulator: {', '.join(CODES)}")
        self.identity_info: dict | None = None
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
        # (a restart after a reboot keeps the one it has: the same storage, as on the device)
        if self._workdir is None:
            self._workdir = Path(tempfile.mkdtemp(prefix="specter-sim-"))
            shared_fs = self.shared_cwd / "fs"
            if not self.fresh and shared_fs.is_dir():
                shutil.copytree(shared_fs, self._workdir / "fs")  # keep the persisted device state
        env = dict(os.environ, SPECTER_LEGACY_ROOT=str(self.legacy_root), SPECTER_NETWORK=self.network,
                   SPECTER_LEGACY_CODE=self.code)
        env.pop("MICROPYPATH", None)
        if self.screenshots:
            if self.xvfb is None:
                self.xvfb = XvfbDisplay()
                self.xvfb.__enter__()
            env.update(SDL_VIDEODRIVER="x11", SDL_AUDIODRIVER="dummy", DISPLAY=self.xvfb.display)
        else:
            env.update(SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy")
        if self.code == "frozen":
            try:
                self._check_frozen(mp)
            except Exception:
                self.stop()
                raise
        if self._log is None:  # a restart writes on where the first boot ended
            self._log = open(self.log_path, "wb") if self.log_path else subprocess.DEVNULL
        cmd = [str(mp), str(TRACE_SIM)]
        try:
            self.proc = subprocess.Popen(cmd, cwd=str(self.cwd), env=env, stdout=self._log,
                                         stderr=subprocess.STDOUT, start_new_session=True)
            self._wait_port(self.gui_port)
            self.gui = GuiChannel(self.gui_port)
            self.identity_info = self.identity(first=True)
        except Exception:
            self.stop()
            raise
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

    def _check_frozen(self, mp: Path) -> None:
        """Before anything runs: no file the unix build freezes is newer than the binary.

        A binary whose frozen application is older than its source tree, or of another lineage,
        would mix its frozen modules with modules of the tree (seen: NameError at start), so it is
        refused here rather than started."""
        newer = newer_sources(self.legacy_root, mp.stat().st_mtime)
        if newer:
            names = ", ".join(newer[:3]) + (f" and {len(newer) - 3} more" if len(newer) > 3 else "")
            raise RuntimeError(f"newer than {mp}, so its frozen application is not what the tree builds: {names}. "
                               f"Rebuild the simulator (make unix), or run it on the source tree with code='source'.")

    def identity(self, first: bool = False) -> dict:
        """What this simulator runs, checked against what was asked for.

        The application says itself where specter was loaded from (the frozen name or a file of
        the source tree) and which commit git_info names; the binary (digest, size, time) and the
        state of the source tree are read on the host. With code="frozen" a simulator that loaded
        specter from the tree raises RuntimeError.

        `first` is the identity start() asks of a simulator it has just launched, the first command
        the device is given: on a loaded host its ack can be slower than a device that is up is
        waited for, so it has FIRST_IDENTITY_SECONDS instead of ACK_SECONDS, the log says how long
        the ack took, and it is not asked again."""
        mp = self.legacy_root / "bin" / "micropython_unix"
        bound = FIRST_IDENTITY_SECONDS if first else ACK_SECONDS
        self.gui.command({"cmd": "identity"}, timeout=bound)
        with self.gui.lock:
            answer = next((e for e in reversed(self.gui.trace) if e.get("event") == "identity"), None)
        if answer is None:
            raise RuntimeError("the simulator did not say where it loaded the application from")
        stat = mp.stat()
        info = {"code": answer["code"], "specter": answer["specter"],
                "application": {"commit": answer["commit"]}, "boot": answer.get("boot", {}),
                "sd": answer.get("sd", "present"),
                "tree": tree_state(self.legacy_root, stat.st_mtime if self.code == "frozen" else None),
                "binary": {"path": str(mp), "bytes": stat.st_size, "sha256": hashlib.sha256(mp.read_bytes()).hexdigest(),
                           "built": time.strftime("%Y-%m-%d %H:%M", time.localtime(stat.st_mtime))}}
        if self.code == "frozen" and info["code"] != "frozen":
            raise RuntimeError(f"{mp} carries no frozen application: the simulator loaded specter from "
                               f"{answer['specter']}. Build it with FROZEN_MANIFEST=manifests/unix.py, "
                               f"or run it on the source tree with code='source'.")
        if self.code == "frozen" and info["tree"]["frozen"] == "stale":
            raise RuntimeError(f"the frozen application of {mp} is of commit {answer['commit'][:7]}, and files "
                               f"of {self.legacy_root} are newer than the binary: rebuild the simulator, or run "
                               f"it on the source tree with code='source'.")
        return info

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
                time.sleep(0.01)
        raise TimeoutError(f"simulator did not open TCP port {port}")

    def exited(self) -> bool:
        """True once the firmware rebooted: in the simulator a reboot ends the process."""
        return self.proc is not None and self.proc.poll() is not None

    def restart(self) -> None:
        """Boot again on the same storage, as after a reboot or a wipe (fs/ is kept)."""
        if not self.exited():
            raise RuntimeError("legacy simulator is still running; restart is only for a rebooted firmware")
        for ch in (self.gui, self.usb, self.qr):
            if ch is not None:
                ch.close()
        self.gui = self.usb = self.qr = None
        # start() again, on what the first boot had: the storage, the display, the log. It
        # selects the code, checks the binary and reads the identity as at the first boot.
        self.start()

    def stop(self) -> None:
        if self.gui is not None:
            try:
                self.gui.send_line("quit")
            except Exception:
                pass
        deadline = time.monotonic() + 0.3
        while self.proc is not None and self.proc.poll() is None and time.monotonic() < deadline:
            time.sleep(0.005)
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
            self._log = None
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
