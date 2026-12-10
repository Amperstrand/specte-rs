#!/usr/bin/env python3
"""The wallet flag of the loopback console: what the tool passes is what the example reads.

  .venv/bin/python rust/board/tools/test_loopback_console.py

No Rust is built and no device is started that is not a Python process of this test. The
first tests read `command_for`; the next hold the three places that name the flag against
each other, so that a change to one fails here and not in a run on a board's substitute; the
last starts a stand-in behind the pty of the tool and reads back what it was given.
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import loopback_console  # noqa: E402

EXAMPLE = HERE.parents[0] / "device" / "examples" / "loopback.rs"


class TheCommand(unittest.TestCase):
    def test_a_program_given_is_the_program(self) -> None:
        self.assertEqual(loopback_console.command_for(Path("/x/loopback"), False), ["/x/loopback"])

    def test_real_adds_the_wallet_flag_after_the_program(self) -> None:
        self.assertEqual(loopback_console.command_for(Path("/x/loopback"), True),
                         ["/x/loopback", "--wallet=real"])

    def test_without_a_program_the_example_is_built_and_the_flag_follows_it(self) -> None:
        calls = []

        def build() -> list[str]:
            calls.append(1)
            return ["/built/examples/loopback"]

        self.assertEqual(loopback_console.command_for(None, True, build=build), ["/built/examples/loopback", "--wallet=real"])
        self.assertEqual(loopback_console.command_for(None, False, build=build), ["/built/examples/loopback"])
        self.assertEqual(len(calls), 2)


class TheFlag(unittest.TestCase):
    def test_the_example_compares_against_the_same_literal(self) -> None:
        source = EXAMPLE.read_text()
        self.assertIn(f'arg == "{loopback_console.WALLET_FLAG}"', source)

    def test_journey_s_console_port_names_it_the_same_way(self) -> None:
        source = (HERE / "journey.py").read_text()
        self.assertIn(f'"{loopback_console.WALLET_FLAG}"', source)


class BehindThePty(unittest.TestCase):
    def test_the_stand_in_receives_the_flag(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            stand_in = Path(tmp) / "says_its_arguments.py"
            stand_in.write_text("import json, sys\nprint(json.dumps(sys.argv[1:]), flush=True)\nsys.stdin.buffer.read(1)\n")
            # the stand-in is Python: the command is the interpreter with the script, as a
            # built example would be the program itself
            command = loopback_console.command_for(None, True, build=lambda: [sys.executable, str(stand_in)])
            dev = loopback_console.Device(command)
            try:
                line = b""
                deadline = time.time() + 10
                while b"\n" not in line and time.time() < deadline:
                    chunk = dev.read()
                    if chunk:
                        line += chunk
                    else:
                        time.sleep(0.05)
                self.assertEqual(json.loads(line.decode()), ["--wallet=real"])
            finally:
                dev.end()


if __name__ == "__main__":
    unittest.main(verbosity=2)
