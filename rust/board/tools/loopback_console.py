#!/usr/bin/env python3
"""The loopback of the device crate as a console, for the board target of the harness without a board.

`tools/run_stories.py --target serial` opens a console and speaks the lines of the Rust port
of the firmware. Without a board that device exists on the host: the example that is all
console (`cargo host-run -p specte-device --example loopback`, from rust/board). This serves
it on a local socket, so that the harness reaches it through a pyserial URL:

    python3 rust/board/tools/loopback_console.py                       # prints socket://127.0.0.1:7100
    tools/run_stories.py --target serial --console socket://127.0.0.1:7100 --spec <legacy commit> \
        --wipe --suite recorded

`--real` gives the device the real wallet behind the model's `Crypto` seam, as `journey.py
--real` does for the journeys: the story suites then run against the wallet, on the host:

    python3 rust/board/tools/loopback_console.py --real
    tools/run_stories.py --target serial --console socket://127.0.0.1:7100 --spec <legacy commit> \
        --wipe --suite recorded

Every connection gets a device of its own. The loopback ends when it is wiped ("the device
starts over; this loopback ends here"), so it is started again at once, and the first screen
of the new device follows the answer of the wipe on the same connection: what a board does.

`--loopback PATH` runs that program instead of building the example (a binary built from
another checkout, with `cargo build -p specte-device --example loopback --target <host>`).
`--usb HOST:PORT` is the wire of Specter-DIY on a TCP port of its own, the legacy simulator's
8789: a wallet that speaks to a Specter-DIY reaches the device there, as `rust/board/README.md`
says. The device of every connection would listen there; as one address is one listener, the
device that finds it taken comes up without its wire. Ends on Ctrl-C or SIGTERM, and the
devices with it.
"""

from __future__ import annotations

import argparse
import os
import pty
import select
import signal
import socket
import subprocess
import sys
import threading
import time
import tty
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
BOARD = ROOT / "rust" / "board"
# the flag the example reads for the real wallet (rust/board/device/examples/loopback.rs); the
# test of this tool holds the three places that name it against each other
WALLET_FLAG = "--wallet=real"
# the flag the example reads for the wire (rust/board/device/examples/loopback.rs)
USB_FLAG = "--usb"


def usb_taken(address: str) -> bool:
    """Whether nothing can listen on `HOST:PORT` of the wire any more. Asked as the loopback
    asks the same address when it binds (`SO_REUSEADDR`): a connection of the device before,
    still closing, does not keep the next one from listening; a device that listens does."""
    host, _, port = address.rpartition(":")
    with socket.socket() as probe:
        probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            probe.bind((host or "127.0.0.1", int(port)))
            return False
        except OSError:
            return True


def host_triple() -> str:
    out = subprocess.run(["rustc", "-vV"], capture_output=True, text=True, check=True).stdout
    return next(line.split(":", 1)[1].strip() for line in out.splitlines() if line.startswith("host:"))


def build_loopback() -> list[str]:
    """Build the example for the host and return the command that is the program itself (not cargo,
    so that ending it ends the device)."""
    triple = host_triple()
    subprocess.run(["cargo", "build", "-q", "--offline", "-p", "specte-device", "--example", "loopback",
                    "--target", triple], cwd=BOARD, check=True)
    meta = subprocess.run(["cargo", "metadata", "--format-version", "1", "--no-deps", "--offline"],
                          cwd=BOARD, capture_output=True, text=True, check=True).stdout
    import json

    target_dir = Path(json.loads(meta)["target_directory"])
    binary = target_dir / triple / "debug" / "examples" / "loopback"
    if not binary.is_file():
        raise SystemExit(f"the loopback was not built where cargo says: {binary}")
    return [str(binary)]


def command_for(loopback: Path | None, real: bool, build=build_loopback, usb: str | None = None) -> list[str]:
    """What is started behind a pty for every connection: the program given, or the example
    built here; then the wallet flag when the device is to have the real wallet, then the
    address of the wire when it is to have one."""
    command = [str(loopback)] if loopback is not None else list(build())
    if real:
        command.append(WALLET_FLAG)
    if usb is not None:
        command.append(f"{USB_FLAG}={usb}")
    return command


class Device:
    """One loopback behind a pty, raw: no echo, no translation, no limit on the length of a line."""

    def __init__(self, command: list[str]):
        self.command = command
        self.master = -1
        self.child: subprocess.Popen | None = None
        self.starts = 0
        self.without_wire: str | None = None
        self.start()

    def start(self) -> None:
        command = self.command
        self.without_wire = None
        usb = next((arg for arg in command if arg.startswith(USB_FLAG + "=")), None)
        if usb is not None and usb_taken(usb.split("=", 1)[1]):
            # another device of this console listens there: this one comes up without its wire
            command = [arg for arg in command if arg != usb]
            self.without_wire = f"without its wire, {usb.split('=', 1)[1]} is taken by another device"
        self.master, slave = pty.openpty()
        tty.setraw(slave)
        self.child = subprocess.Popen(command, stdin=slave, stdout=slave, stderr=subprocess.DEVNULL,
                                      start_new_session=True)
        os.close(slave)
        self.starts += 1

    def alive(self) -> bool:
        return self.child is not None and self.child.poll() is None

    def write(self, data: bytes) -> None:
        os.write(self.master, data)

    def read(self, size: int = 4096) -> bytes:
        try:
            return os.read(self.master, size)
        except OSError:
            return b""

    def end(self) -> None:
        if self.child is not None and self.child.poll() is None:
            self.child.terminate()
            try:
                self.child.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self.child.kill()
                self.child.wait()
        if self.master >= 0:
            os.close(self.master)
            self.master = -1


def up(dev: Device, what: str, log) -> None:
    """Says a device is up. When it came up without its wire, standard output says so as well as
    the log: the address printed at the start is then nobody's for the connection."""
    log(f"{what} ({dev.starts})" + (f", {dev.without_wire}" if dev.without_wire else ""))
    if dev.without_wire:
        print(f"usb: a device came up {dev.without_wire}", flush=True)


def serve(conn: socket.socket, command: list[str], log) -> None:
    """One connection: what comes from the client goes to the device, a line at a time; what the
    device says goes to the client. A device that ended is started again at once."""
    dev = Device(command)
    up(dev, "device up", log)
    pending = b""
    try:
        while True:
            readable, _, _ = select.select([conn, dev.master], [], [])
            if conn in readable:
                data = conn.recv(4096)
                if not data:
                    break
                pending += data
                while b"\n" in pending:
                    line, pending = pending.split(b"\n", 1)
                    if not dev.alive():
                        dev.end()
                        dev.start()
                        up(dev, "device started over", log)
                    dev.write(line + b"\n")
                    if line.strip() == b"!wipe":
                        # the device answers and ends; nothing more is read from it before it does
                        try:
                            dev.child.wait(timeout=10)
                        except subprocess.TimeoutExpired:
                            log("the device did not end on !wipe")
            if dev.master in readable:
                data = dev.read()
                if not data:
                    if not dev.alive():
                        # it said all it had to; the next device's first screen is what the harness waits for
                        dev.end()
                        dev.start()
                        up(dev, "device started over", log)
                    continue
                conn.sendall(data)
    except OSError:
        pass
    finally:
        dev.end()
        try:
            conn.close()
        except OSError:
            pass
        log("connection closed")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--port", type=int, default=7100, help="the local port the console is served on")
    ap.add_argument("--loopback", type=Path, help="the loopback program, built already (default: build it)")
    ap.add_argument("--usb", metavar="HOST:PORT",
                    help="the device's wire on this address, as the legacy simulator has it on 127.0.0.1:8789")
    ap.add_argument("--real", action="store_true",
                    help="the device has the real wallet behind the model's Crypto seam (--wallet=real)")
    ap.add_argument("--quiet", action="store_true",
                    help="no log: only the URL is printed, and the lines of the wire (its address, "
                         "and a device that came up without it)")
    args = ap.parse_args()

    command = command_for(args.loopback, args.real, usb=args.usb)

    srv = socket.socket()
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("127.0.0.1", args.port))
    srv.listen(8)
    url = f"socket://127.0.0.1:{args.port}"
    print(url, flush=True)
    if args.usb is not None:
        print(f"usb={args.usb}", flush=True)

    def log(text: str) -> None:
        if not args.quiet:
            print(f"loopback console: {time_stamp()} {text}", file=sys.stderr, flush=True)

    def time_stamp() -> str:
        return time.strftime("%H:%M:%S", time.gmtime())

    stop = threading.Event()

    def end(signum, _frame):
        stop.set()
        srv.close()

    signal.signal(signal.SIGTERM, end)
    signal.signal(signal.SIGINT, end)
    while not stop.is_set():
        try:
            conn, _ = srv.accept()
        except OSError:
            break
        threading.Thread(target=serve, args=(conn, command, log), daemon=True).start()
    return 0


if __name__ == "__main__":
    sys.exit(main())
