#!/usr/bin/env python3
"""The console of the board as lines over stdio (lane opencode-satochip, 2026-12-16).

stdin: a line is a command for the board; it goes to the FIFO the console daemon of the
bench reads. stdout: what the board said, as it said it (the bytes of the daemon's log
without the stamps), in lines. Left out: the lines the keeper of the console writes (the
feature `bench-console` of the image), and the acknowledgements the daemon's own campaign
gets for its `TEST_` lines. With `--reset`, the board is sent `!reset` at the start, so
that the boot report and the first screen follow, as a device that starts over does.

    ssh ai-legion-small python3 /tmp/opencode/satochip-board/console-bridge.py [--reset]
"""
import ast
import json
import os
import select
import sys
import time

LOG = "/tmp/opencode/f469-console.log"
FIFO = "/tmp/opencode/f469-console.in"


def send(line: bytes) -> None:
    """A line to the FIFO, the way the campaign writes it: never blocked on a reader."""
    try:
        fd = os.open(FIFO, os.O_WRONLY | os.O_NONBLOCK)
    except OSError as error:
        sys.stderr.write(f"!! the FIFO of the console: {error}\n")
        sys.stderr.flush()
        return
    try:
        os.write(fd, line)
    except OSError as error:
        sys.stderr.write(f"!! the console did not take the line: {error}\n")
        sys.stderr.flush()
    finally:
        os.close(fd)


def said(line: bytes) -> bytes | None:
    """The bytes of a line of the log that are what the board said, or None."""
    if b" b'" not in line or b" >>> " in line:
        return None
    _, _, rest = line.partition(b" ")
    try:
        value = ast.literal_eval(rest.decode("utf-8", "replace"))
    except (SyntaxError, ValueError):
        return None
    return value if isinstance(value, bytes) else None


def keep(line: bytes) -> bool:
    """Whether a line of the board is for the tool on the other end of the pipe."""
    if not line.strip() or line.startswith(b"keep "):
        return False
    if line.startswith(b"{"):
        try:
            event = json.loads(line)
        except ValueError:
            return True
        if isinstance(event, dict) and event.get("event") == "ack":
            said_cmd = str(event.get("cmd") or event.get("line") or "")
            if said_cmd.startswith("TEST_"):
                return False
    return True


def main() -> int:
    reset = "--reset" in sys.argv[1:]
    log = open(LOG, "rb")
    log.seek(0, os.SEEK_END)
    out = sys.stdout.buffer
    pending = b""
    unsent = b""
    if reset:
        send(b"!reset\n")
    while True:
        ready, _, _ = select.select([0], [], [], 0)
        if ready:
            chunk = os.read(0, 4096)
            if not chunk:
                return 0
            unsent += chunk
            while b"\n" in unsent:
                line, _, unsent = unsent.partition(b"\n")
                line = line.rstrip(b"\r")
                if line.strip():
                    send(line + b"\n")
        chunk = log.read()
        if not chunk:
            # a file is always ready: the wait is the pause of the poll
            time.sleep(0.05)
            continue
        for raw in chunk.split(b"\n"):
            board = said(raw)
            if board is None:
                continue
            pending += board
            while b"\n" in pending:
                line, _, pending = pending.partition(b"\n")
                line = line.rstrip(b"\r")
                if keep(line):
                    out.write(line + b"\n")
        out.flush()


if __name__ == "__main__":
    sys.exit(main())
