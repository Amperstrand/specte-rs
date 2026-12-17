#!/usr/bin/env python3
"""Drive a device over its console line by hand, and print what comes back.

For the board window: open the ST-LINK virtual COM port, read the boot report, send the lines
one after the other and print every line that comes back. A line is sent once the answer to
the one before it has arrived.

    python3 tools/console.py --port /dev/ttyACM0 '{"cmd":"screen"}' '!status'

Without a board, ``--loopback`` does the same against the device that is all console on the
host (``cargo run -p specte-device --example loopback``), over its standard input and output:

    python3 tools/console.py --loopback '{"cmd":"screen"}' '{"cmd":"digits","value":"1234"}'

The protocol is the one ``specte_device::session`` documents. Plain lines come at boot; a
command answers with a screen event and then an acknowledgement; a refused command answers
with the acknowledgement alone; ``!status`` and ``!identity`` answer with their event; ``quit``
and ``!reset`` are acknowledged and then the device starts over.

The board tells what it found out about itself once, at boot, ending in a line that says
``console up``, and the first screen follows it at once. A COM port discards what arrived
before it was opened (pyserial flushes its input on open), so open the port first and reset
the board after. With ``--wait-boot 120`` the script waits that long for the boot report and
the first screen before it sends anything:

    python3 tools/console.py --port /dev/ttyACM0 --wait-boot 120 '{"cmd":"screen"}' '!status'
    python3 tools/console.py --port rfc2217://ai-legion-small:49877 --wait-boot 120 ...

The exit code is 0 when every line got the answer it asks for, 1 when one was refused or was
not answered in time, 2 for wrong use.
"""

from __future__ import annotations

import argparse
import json
import os
import select
import subprocess
import sys
import time
from pathlib import Path

BOARD_DIR = Path(__file__).resolve().parent.parent

# The event that answers a line: the acknowledgement for a command, the event of a control
# line that has one.
ANSWER_OF = {"!status": "status", "!identity": "identity"}


class SerialPort:
    """The console as pyserial sees it: a COM port on the machine the board is on, or a URL
    for one served over the network (`rfc2217://host:port`: the bench exporter's)."""

    def __init__(self, path: str, baud: int) -> None:
        import serial  # pyserial; the only dependency outside the standard library

        self.port = serial.serial_for_url(path, baud, timeout=1.0, do_not_open=True)
        self.pending = b""
        self.port.open()
        # Opening flushes what came before. For a fresh device that is right: the script reads
        # the boot report itself (`--wait-boot`). A device that has been running and is not
        # reset loses its boot report here, as it would on a COM port.

    def readline(self) -> bytes | None:
        """The next whole line without its end, or None when none is complete.

        What arrived in part waits for the rest: pyserial's own `readline` hands a part back
        when its time is up, and a line of a framebuffer dump takes longer than that. A line
        that is held already is returned without a read, and a read asks for one byte and then
        takes what came with it: `read` of pyserial waits for as many bytes as it is asked for,
        until its time is up, and asked for more than a line it gave a line a second (twelve
        for a boot report, on the console the bench serves).
        """
        began = time.monotonic()
        while True:
            end = self.pending.find(b"\n")
            if end >= 0:
                line, self.pending = self.pending[:end], self.pending[end + 1 :]
                return line.rstrip(b"\r\n\x00")
            chunk = self.port.read(1)
            if not chunk:
                if time.monotonic() - began >= self.port.timeout:
                    return None
                continue
            waiting = self.port.in_waiting
            chunk += self.port.read(waiting) if waiting else b""
            self.pending += chunk

    def send(self, line: str) -> None:
        self.port.write(line.encode("utf-8") + b"\n")
        self.port.flush()

    def close(self) -> None:
        self.port.close()


class LoopbackPort:
    """The device that is all console, started for this run."""

    def __init__(
        self,
        network: str,
        quiet_seconds: float = 1.0,
        more: list[str] | None = None,
        stderr: int | None = None,
    ) -> None:
        """Start the loopback for `network`, with `more` arguments after it.

        `stderr` is what the device's error stream is (as `subprocess.Popen` takes it): by
        default the stream of whoever started it; a test that reads what the device says there
        passes `subprocess.PIPE`.
        """
        # The environment variable SPECTE_LOOPBACK names a binary already built (a release
        # build, say): it starts faster than `cargo host-run` does. `more` is more arguments
        # for the device, after the network.
        built = os.environ.get("SPECTE_LOOPBACK")
        command = [built, network] if built else [
            "cargo", "host-run", "-q", "-p", "specte-device", "--example", "loopback", "--", network,
        ]
        self.child = subprocess.Popen(
            command + (more or []),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=stderr,
            cwd=BOARD_DIR,
        )
        # A pipe has no timeout of its own: a read that waits is a read that never returns.
        # So the pipe is asked first whether anything is there, and read raw: a buffered
        # reader would take several lines at once, where the question cannot see them.
        self.pipe = self.child.stdout.fileno()
        self.quiet_seconds = quiet_seconds
        self.pending = b""

    def readline(self) -> bytes | None:
        while b"\n" not in self.pending:
            there, _, _ = select.select([self.pipe], [], [], self.quiet_seconds)
            if not there:
                return None
            chunk = os.read(self.pipe, 4096)
            if not chunk:  # the device ended its output
                return None
            self.pending += chunk
        line, _, self.pending = self.pending.partition(b"\n")
        return line.rstrip(b"\r")

    def send(self, line: str) -> None:
        try:
            self.child.stdin.write(line.encode("utf-8") + b"\n")
            self.child.stdin.flush()
        except BrokenPipeError as error:
            raise SystemExit(f"!! the loopback device is gone (exit {self.child.poll()}), nothing to send to")

    def close(self) -> None:
        # The device may be gone already (after `quit`): closing must not fail then.
        try:
            self.child.stdin.close()
        except BrokenPipeError:
            pass
        try:
            self.child.wait(timeout=10)
        except subprocess.TimeoutExpired:
            self.child.kill()


def event_of(raw: bytes) -> dict | None:
    """A console line as an event, or None for a plain line."""
    try:
        value = json.loads(raw)
    except ValueError:
        return None
    return value if isinstance(value, dict) else None


def read_for(port, quiet_seconds: float, cap_seconds: float = 30.0) -> list[bytes]:
    """Read and return the lines that come, until `quiet_seconds` pass without one."""
    lines: list[bytes] = []
    began = time.monotonic()
    while time.monotonic() - began < cap_seconds:
        raw = port.readline()
        if raw is None:
            if time.monotonic() - began >= quiet_seconds:
                break
            continue
        lines.append(raw)
        began = time.monotonic()
    return lines


def wait_for_boot(port, cap_seconds: float) -> bool:
    """Read the boot report and the first screen after it. False when it does not come."""
    began = time.monotonic()
    up = False
    while time.monotonic() - began < cap_seconds:
        raw = port.readline()
        if raw is None:
            continue
        show("<=", raw)
        if raw.endswith(b"console up"):
            up = True
        elif up:
            event = event_of(raw)
            if event is not None and event.get("event") == "screen":
                return True
    return False


def show(prefix: str, raw: bytes) -> None:
    print(f"{prefix} {raw.decode('utf-8', errors='replace')}", flush=True)


def drive(
    port,
    lines: list[str],
    quiet: float,
    answer_timeout: float,
    boot_wait: float | None = None,
) -> int:
    """Listen for the boot, send each line and wait for its answer: the exit code."""
    if boot_wait is None:
        for raw in read_for(port, quiet):
            show("<=", raw)
    elif not wait_for_boot(port, boot_wait):
        print(f"!! no boot report within {boot_wait:g} s", file=sys.stderr, flush=True)
        return 1
    bad = 0
    for line in lines:
        show("=>", line.encode("utf-8"))
        port.send(line)
        want = ANSWER_OF.get(line.split(" ", 1)[0], "ack")
        got: dict | None = None
        began = time.monotonic()
        while got is None and time.monotonic() - began < answer_timeout:
            raw = port.readline()
            if raw is None:
                continue
            show("<=", raw)
            event = event_of(raw)
            if event is not None and event.get("event") == want:
                got = event
        if got is None:
            print(f"!! no {want} within {answer_timeout:g} s", file=sys.stderr, flush=True)
            bad += 1
        elif want == "ack" and got.get("ok") is not True:
            print(f"!! refused: {got.get('error')}", file=sys.stderr, flush=True)
            bad += 1
    # after `quit` or `!reset` the device boots again, and the boot report is worth having
    restarts = any(line.split(" ", 1)[0] in ("quit", "!reset") for line in lines)
    if boot_wait is not None and restarts and bad == 0:
        wait_for_boot(port, boot_wait)
    else:
        for raw in read_for(port, quiet):
            show("<=", raw)
    print(f"== {len(lines) - bad} of {len(lines)} lines answered", flush=True)
    return 1 if bad else 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("lines", nargs="*", help="the lines to send, one after the other")
    parser.add_argument(
        "--port",
        help="the COM port of the board, or a pyserial URL for it (rfc2217://host:port)",
    )
    parser.add_argument("--baud", type=int, default=115200)
    parser.add_argument(
        "--loopback",
        action="store_true",
        help="no board: the device that is all console, on this host",
    )
    parser.add_argument("--network", default="regtest", help="the loopback device's network")
    parser.add_argument(
        "--listen",
        type=float,
        default=2.0,
        help="seconds without a line that end listening, before and after (default 2)",
    )
    parser.add_argument(
        "--wait-boot",
        type=float,
        default=None,
        metavar="SECONDS",
        help="the board is reset once the port is open: wait up to so many seconds for its "
        "boot report and the first screen before anything is sent",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=5.0,
        help="seconds without an answer that count as none (default 5)",
    )
    args = parser.parse_args()
    if args.loopback == bool(args.port):
        parser.error("give exactly one of --port and --loopback")

    port = LoopbackPort(args.network) if args.loopback else SerialPort(args.port, args.baud)
    try:
        return drive(port, args.lines, args.listen, args.timeout, args.wait_boot)
    except KeyboardInterrupt:
        return 130
    except BrokenPipeError as error:
        print(f"!! the device is gone: {error}", file=sys.stderr, flush=True)
        return 1
    finally:
        port.close()


if __name__ == "__main__":
    sys.exit(main())
