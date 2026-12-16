#!/usr/bin/env python3
"""A card the board holds in its slot, for a host (lane opencode-satochip, 2026-12-16).

The socket `satochip-tool --socket <path>` speaks to, in the frames of `unix.rs` (a tag, a
length of two bytes, a payload: `0x01` transmit, `0x02` reset, `0x03` present; `0x81` the
answer, `0x80` the failure), answered over the console of the board with its command
`card` (the feature `card-relay` of the image).

    python3 relay.py /tmp/satochip-board-relay.sock            # serves until it is stopped
"""
import json
import os
import select
import socket
import struct
import subprocess
import sys
import time

BRIDGE = [
    "ssh", "-o", "ConnectTimeout=10", "ai-legion-small", "python3",
    "/tmp/opencode/satochip-board/console-bridge.py",
]
TRANSMIT, RESET, PRESENT, ANSWER, FAILURE = 1, 2, 3, 0x81, 0x80


class Console:
    """The board over the bridge: a line goes in, its lines come out."""

    def __init__(self, command: list[str]) -> None:
        self.child = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        self.pending = b""

    def readline(self, timeout: float) -> bytes | None:
        deadline = time.monotonic() + timeout
        while b"\n" not in self.pending:
            left = deadline - time.monotonic()
            if left <= 0:
                return None
            ready, _, _ = select.select([self.child.stdout], [], [], left)
            if not ready:
                return None
            chunk = os.read(self.child.stdout.fileno(), 1 << 16)
            if not chunk:
                raise SystemExit("!! the console of the board ended")
            self.pending += chunk
        line, _, self.pending = self.pending.partition(b"\n")
        return line.rstrip(b"\r")

    def send(self, line: str) -> None:
        self.child.stdin.write(line.encode("utf-8") + b"\n")
        self.child.stdin.flush()

    def ask(self, command: dict, timeout: float = 90.0) -> tuple[dict | None, dict | None]:
        """A command driven to its acknowledgement. Said: the event `card`, and the ack."""
        self.send(json.dumps(command))
        began = time.monotonic()
        card = None
        while True:
            left = timeout - (time.monotonic() - began)
            if left <= 0:
                return card, None
            raw = self.readline(left)
            if raw is None:
                return card, None
            try:
                event = json.loads(raw)
            except ValueError:
                continue
            if not isinstance(event, dict):
                continue
            if event.get("event") == "card":
                card = event
            if event.get("event") == "ack" and event.get("cmd") == "card":
                return card, event


def readn(conn: socket.socket, count: int) -> bytes | None:
    data = b""
    while len(data) < count:
        chunk = conn.recv(count - len(data))
        if not chunk:
            return None
        data += chunk
    return data


def handle(console: Console, tag: int, payload: bytes) -> tuple[int, bytes]:
    command = {
        TRANSMIT: {"cmd": "card", "apdu": payload.hex()},
        RESET: {"cmd": "card", "reset": True},
        PRESENT: {"cmd": "card", "present": True},
    }
    if tag not in command:
        return FAILURE, f"unknown request {tag}".encode()
    card, ack = console.ask(command[tag])
    if ack is None:
        return FAILURE, b"no answer of the board in time"
    if not ack.get("ok"):
        return FAILURE, str(ack.get("error")).encode()
    if card is None or "error" in card:
        return FAILURE, str((card or {}).get("error", "the board said nothing of the card")).encode()
    return ANSWER, bytes.fromhex(card["hex"])


def serve(path: str) -> int:
    if os.path.exists(path):
        os.unlink(path)
    listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    listener.bind(path)
    listener.listen(1)
    print(f"serving {path}", flush=True)
    console = Console(BRIDGE)
    while True:
        conn, _ = listener.accept()
        with conn:
            while True:
                head = readn(conn, 3)
                if head is None:
                    break
                (length,) = struct.unpack(">H", head[1:3])
                payload = readn(conn, length) if length else b""
                if payload is None:
                    break
                tag, answer = handle(console, head[0], payload)
                conn.sendall(bytes([tag]) + struct.pack(">H", len(answer)) + answer)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    sys.exit(serve(sys.argv[1]))
