#!/usr/bin/env python3
"""`SerialPort.readline` of `rust/board/tools/console.py`: what it returns, and what it asks of
the port. The port of pyserial is replaced by one whose time is ten milliseconds (a second on
the console of a board) and which counts how many of them it was made to wait.

    python3 rust/board/tools/test_console.py

Not in the list of the tools' tests of `tools/gate.sh` yet: that file is one of D1, and the note
of the window of #426 says that no file of D1 is changed in the window. The owner's word is
asked for there.
"""

from __future__ import annotations

import sys
import time
import unittest
from pathlib import Path
from unittest import mock

import serial

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import console  # noqa: E402


class PortAsPyserial:
    """What `SerialPort` sees of a port of pyserial. `read(n)` waits for n bytes, until the time
    of the port is up, then hands what came; `in_waiting` is how many are there. `waited` is
    the time of the port, counted each time it waited for bytes that were not there."""

    def __init__(self, came: bytes, timeout: float = 0.01) -> None:
        self.buffer = bytearray(came)
        self.timeout = timeout
        self.waited = 0.0
        self.reads: list[int] = []

    def open(self) -> None:
        pass

    def close(self) -> None:
        pass

    def write(self, data: bytes) -> int:
        return len(data)

    def flush(self) -> None:
        pass

    @property
    def in_waiting(self) -> int:
        return len(self.buffer)

    def read(self, size: int) -> bytes:
        self.reads.append(size)
        if len(self.buffer) < size:
            time.sleep(self.timeout)
            self.waited += self.timeout
        chunk = bytes(self.buffer[:size])
        del self.buffer[:size]
        return chunk


def port_of(came: bytes) -> tuple[console.SerialPort, PortAsPyserial]:
    """A `SerialPort` on a port of pyserial that was given `came` and has it waiting."""
    port = PortAsPyserial(came)
    with mock.patch.object(serial, "serial_for_url", return_value=port):
        return console.SerialPort("/dev/a-port-that-is-not-opened", 115200), port


class TheLineRead(unittest.TestCase):
    def test_the_lines_that_came_together_are_returned_without_a_wait(self) -> None:
        port, fake = port_of(b'{"a":1}\n{"b":2}\n{"c":3}\n')
        self.assertEqual([port.readline() for _ in range(3)], [b'{"a":1}', b'{"b":2}', b'{"c":3}'])
        self.assertEqual(fake.waited, 0.0)
        self.assertEqual(fake.reads, [1, 23])

    def test_nothing_is_none_after_the_time_of_the_port(self) -> None:
        port, fake = port_of(b"")
        self.assertIsNone(port.readline())
        self.assertEqual(fake.waited, fake.timeout)
        self.assertEqual(fake.reads, [1])

    def test_what_came_in_part_waits_for_the_rest(self) -> None:
        port, fake = port_of(b'{"cmd":"sign","res')
        self.assertIsNone(port.readline())
        self.assertEqual(fake.waited, fake.timeout)
        fake.buffer += b'ult":"ok"}\n'
        self.assertEqual(port.readline(), b'{"cmd":"sign","result":"ok"}')
        self.assertIsNone(port.readline())

    def test_the_end_of_a_line_is_not_part_of_it(self) -> None:
        port, _ = port_of(b"specte-board: up; console up\r\n{\"event\":\"screen\"}\r\n")
        self.assertEqual(port.readline(), b"specte-board: up; console up")
        self.assertEqual(port.readline(), b'{"event":"screen"}')

    def test_a_line_longer_than_one_read_is_whole(self) -> None:
        line = b"x" * 5000 + b"\n"
        port, fake = port_of(line[:900])
        self.assertIsNone(port.readline())
        fake.buffer += line[900:]
        fake.reads = []
        self.assertEqual(port.readline(), b"x" * 5000)
        self.assertEqual(fake.reads, [1, 4100])


if __name__ == "__main__":
    unittest.main()
