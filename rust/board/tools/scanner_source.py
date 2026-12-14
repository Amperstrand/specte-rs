#!/usr/bin/env python3
"""The source of codes of the loopback: the port its scanner reads (`--scanner=<host>:<port>`).

The board has the GM65 of the camera host on its UART; the loopback has a TCP port instead
(`rust/board/device/examples/loopback/scanner.rs`). A host writes one code per line to it: the
code, then an end of line. Nothing of the module is on that road, no UART and no driver; what
the device does with a code is what the firmware does with a frame (`Scanner::read`), and the
lines of the console that follow a code are the device's own: the event of the scanner first
(`{"event":"scanner","frame":N,"bytes":M}`), then the lines of the session, to its
acknowledgement of the frame.

`qr_sign.run_journey(.., via="scanner")` shows the wallet's codes here, where `via="console"`
sends them as `qr` lines; `journey.py --loopback --real --journey qr-sign --via scanner` drives
that, and the loopback of the run is started with the port of the source (`journey.SCANNER_FLAG`).
"""

from __future__ import annotations

import socket
import time

from console import event_of

FLAG = "--scanner"


class SourceError(Exception):
    """What the source could not do, or what the device did not say of a code."""


def address_of(host_port: str) -> tuple[str, int]:
    """`HOST:PORT` as the loopback was given it (`--scanner=127.0.0.1:7101`); `127.0.0.1` where
    no host is written."""
    if ":" not in host_port:
        raise SourceError(f"not HOST:PORT: {host_port!r}")
    host, _, port = host_port.rpartition(":")
    if not port.isdigit() or not 0 < int(port) < 65536:
        raise SourceError(f"not HOST:PORT: {host_port!r}")
    return host or "127.0.0.1", int(port)


def line_of(frame: str) -> bytes:
    """What goes to the port for one code: its UTF-8, and one end of line. A code cannot hold
    an end of line of its own: the port would read two codes of it, and the device would be
    asked for the second."""
    if "\n" in frame:
        raise SourceError("a code cannot hold an end of line")
    return frame.encode("utf-8") + b"\n"


class Source:
    """The port the loopback reads codes from. One connection per code, as the client of the
    legacy connects to the wire: closed once the code is written."""

    def __init__(self, host_port: str) -> None:
        self.address = address_of(host_port)

    def __str__(self) -> str:
        return f"{self.address[0]}:{self.address[1]}"

    def show(self, frame: str) -> None:
        """Write one code to the port."""
        try:
            with socket.create_connection(self.address, timeout=10) as sock:
                sock.sendall(line_of(frame))
        except OSError as error:
            raise SourceError(f"the source on {self} could not be written: {error}") from error


def said_of(device, source: Source, frame: str, timeout: float = 120.0) -> tuple[list[dict], dict | None]:
    """One code to the source, and what the console says of it: the events up to the
    acknowledgement of the session, as `journey.Device.ask` returns them for a `qr` line. No
    line is sent on the console: the device hears of the code from its scanner alone."""
    source.show(frame)
    device.say(f"> scanner: {len(frame)} bytes, {frame[:60]}{'...' if len(frame) > 60 else ''}")
    began = time.monotonic()
    events: list[dict] = []
    while time.monotonic() - began < timeout:
        raw = device.port.readline()
        if raw is None:
            continue
        event = event_of(raw)
        device.say(f"< {raw.decode('utf-8', errors='replace')}")
        if event is None:
            continue
        events.append(event)
        if event.get("event") == "screen":
            device.screen = event
        if event.get("event") == "ack":
            return events, event
    raise SourceError(f"the device said nothing of a code written to the source in {timeout} s: no scan open?")
