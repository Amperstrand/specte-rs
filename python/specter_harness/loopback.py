"""The Rust device application on the host: the loopback example as a target of the keywords.

The example of the device crate that is all console (`rust/board/device/examples/loopback.rs`)
is the session the firmware runs (`specte-device::Session`) behind standard input and output:
it reads the lines the harness sends the way the firmware's loop reads them, and writes what
the firmware writes. Those are the lines of the console the board target reads
(serial_board.py): `{"event":"screen",..,"seq":N}` for every screen shown, `{"event":"ack",..}`
for every command, the request of the host and its answer as `{"event":"host",..}` (BoardUSB),
and `!identity`, `!status` and `!fb`. So the keywords need nothing of their own here: what the
example writes goes into the channel a board's console goes into, and the channel's lines go to
the example's standard input. No port is bound, no board is involved, no network namespace.

    SPECTE_LOOPBACK=<binary> robot --pythonpath python --variable SPECTER_TARGET:loopback ...

`SPECTE_LOOPBACK` names the example built for the host (`cargo build --locked -p specte-device
--example loopback --target x86_64-unknown-linux-gnu` from `rust/board`: the workspace builds
for the board by default, and the gate's step "Loopback:" exports the variable for the tests
of the tools). Without the variable the example is built here, under the target directory
cargo names. `SPECTE_LOOPBACK_SD` is a raw FAT volume (`rust/board/tools/sdcard.py make`):
every device comes up with a copy of it, a fresh card in each, as the legacy simulator gives
one; without it the device has no card (`!status` says `"sd": false`).

The device comes up fresh, as the firmware's does: a process is a device, with no PIN and no
key kept from one start to the next (the example keeps a keystore at rest only with `--flash`,
which is not passed here), whatever `fresh` says. On a wipe the example answers, says that the
device starts over, and ends: the next device is started at once under the same console, and
its first screen follows on that console, as a board's does after a reset. The sequence numbers
restart at 1 with every start, and the console numbers them on (BoardConsole).
"""

from __future__ import annotations

import json
import os
import select
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from .serial_board import BoardConsole, SerialBoard

ROOT = Path(__file__).resolve().parents[2]
BOARD = ROOT / "rust" / "board"


def host_triple() -> str:
    out = subprocess.run(["rustc", "-vV"], capture_output=True, text=True, check=True).stdout
    return next(line.split(":", 1)[1].strip() for line in out.splitlines() if line.startswith("host:"))


def build_loopback() -> Path:
    """Build the example for the host, with the lock, and return the program itself."""
    triple = host_triple()
    subprocess.run(["cargo", "build", "--locked", "-q", "-p", "specte-device", "--example", "loopback",
                    "--target", triple], cwd=BOARD, check=True)
    meta = subprocess.run(["cargo", "metadata", "--format-version", "1", "--no-deps"], cwd=BOARD,
                          capture_output=True, text=True, check=True).stdout
    binary = Path(json.loads(meta)["target_directory"]) / triple / "debug" / "examples" / "loopback"
    if not binary.is_file():
        raise RuntimeError(f"the loopback was not built where cargo says: {binary}")
    return binary


class PipeConsole:
    """The standard input and output of the example as the port BoardConsole reads: a read waits
    `timeout` for bytes and comes back empty-handed at the end of the file or once the port is
    closed; a write is one line, flushed."""

    def __init__(self, proc: subprocess.Popen, timeout: float = 0.01):
        self.proc = proc
        self.timeout = timeout

    def read(self, size: int = 4096) -> bytes:
        try:
            fd = self.proc.stdout.fileno()
        except ValueError:  # closed under the reader
            return b""
        if not select.select([fd], [], [], self.timeout)[0]:
            return b""
        return os.read(fd, size)

    def write(self, data: bytes) -> None:
        self.proc.stdin.write(data)
        self.proc.stdin.flush()

    def flush(self) -> None:
        pass

    def close(self) -> None:
        for pipe in (self.proc.stdin, self.proc.stdout):
            try:
                pipe.close()
            except OSError:
                pass


class LoopbackDevice(SerialBoard):
    """The example behind its console: a process is a device, fresh at every start. The board
    target's ways of asking (`!identity`, `!status`, `!fb`) are the example's own."""

    def __init__(self, binary: Path | str | None = None, network: str = "regtest", fresh: bool = True,
                 boot_timeout: float = 60.0, log_path: Path | None = None, screenshots: bool = False,
                 sd: Path | str | None = None):
        super().__init__(url=None, fresh=fresh, boot_timeout=boot_timeout, log_path=log_path,
                         screenshots=screenshots)
        self.binary = Path(binary) if binary else None  # an empty name is no name
        self.network = network
        self.sd = Path(sd) if sd is not None else None
        self.proc: subprocess.Popen | None = None
        self.starts = 0
        self._scratch: tempfile.TemporaryDirectory | None = None
        self._work: Path | None = None  # where the device of the run keeps its card and its stderr
        self._stderr: list[bytes] = []

    def _command(self) -> list[str]:
        """The program of a device: the example (built here when none was given), the network it
        says it is on, and a card of its own when one was given. Every device gets a directory
        of its own for the card and for what it says on stderr."""
        self._cleanup()
        if self.binary is None:
            self.binary = build_loopback()
        self._scratch = tempfile.TemporaryDirectory(prefix="loopback-")
        self._work = Path(self._scratch.name)
        command = [str(self.binary), self.network]
        if self.sd is not None:
            card = self._work / "card.img"
            shutil.copyfile(self.sd, card)
            command.append(f"--sd={card}")
        return command

    def start(self) -> dict:
        """Start the device, wait for its first screen (the boot), and read what it says it is."""
        try:
            began = time.monotonic()
            first = self._spawn(self._command())
            self.boot_seconds = time.monotonic() - began
            self.boot_screen = first
            self.read_identity()
        except Exception:
            self.stop()
            raise
        return first

    def _spawn(self, command: list[str], wait: bool = True) -> dict | None:
        with open(self._work / "stderr.log", "wb") as err:
            proc = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=err)
        self.proc = proc
        self.starts += 1
        if self.gui is None:
            self.gui = BoardConsole(transport=PipeConsole(proc))
        else:
            self.gui.reattach(PipeConsole(proc))
        if not wait:
            return None
        first = self.gui.wait_screen(None, timeout=self.boot_timeout)
        if first is None:
            raise TimeoutError(f"no screen within {self.boot_timeout:.0f} s from {command[0]} "
                               f"(exit code {proc.poll()})")
        return first

    def exited(self) -> bool:
        return self.proc is not None and self.proc.poll() is not None

    def restart(self) -> None:
        """The device that ended (a wipe) is started again under the same console; its first
        screen is what the caller waits for."""
        self._end_process()
        self._spawn(self._command(), wait=False)

    def _end_process(self) -> None:
        """End the device that runs, if it still does: its reader stops before its pipes close
        (a descriptor taken again is never read), and what it said on stderr is kept for the log."""
        proc, self.proc = self.proc, None
        if self.gui is not None:
            self.gui.detach()
        if proc is not None:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
            for pipe in (proc.stdin, proc.stdout):
                try:
                    pipe.close()
                except OSError:
                    pass
        if self._work is not None:
            err = self._work / "stderr.log"
            if err.is_file() and err.stat().st_size:
                self._stderr.append(err.read_bytes())
        self._cleanup()

    def _cleanup(self) -> None:
        if self._scratch is not None:
            self._scratch.cleanup()
            self._scratch = None
            self._work = None

    def stop(self) -> None:
        self._end_process()
        if self.gui is not None:
            if self.log_path is not None:
                Path(self.log_path).parent.mkdir(parents=True, exist_ok=True)
                with open(self.log_path, "wb") as log:
                    log.write(b"".join(line + b"\n" for line in self.gui.raw_log))
                    for chunk in self._stderr:
                        log.write(b"--- the loopback said on stderr ---\n" + chunk)
            self.gui.close()
            self.gui = None
