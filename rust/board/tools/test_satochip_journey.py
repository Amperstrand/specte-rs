#!/usr/bin/env python3
"""The console `satochip_journey.py` runs on: a board's with `--port`, the loopback's with
`--socket`.

  .venv/bin/python rust/board/tools/test_satochip_journey.py

Nothing is opened and no journey runs: the two ports are replaced, and what is asked of them
is written down. The command line is tried as far as `open_console`, which is stopped there,
and on a board as far as the boot report.
"""

from __future__ import annotations

import contextlib
import io
import sys
import tempfile
import unittest
from argparse import Namespace
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import satochip_journey as sj  # noqa: E402


class Stopped(Exception):
    """Where the run is stopped: before the console is opened, or at the boot report."""


def how_far(argv: list[str]) -> dict:
    """What `open_console` is given for this command line, then a stop."""
    seen: dict = {}

    def open_console(args):
        seen.update(vars(args))
        raise Stopped()

    with (
        mock.patch.object(sys, "argv", ["satochip_journey.py", *argv]),
        mock.patch.object(sj, "open_console", side_effect=open_console),
        mock.patch.object(sj.j, "Core"),
        contextlib.redirect_stdout(io.StringIO()),
    ):
        try:
            sj.main()
        except Stopped:
            return seen
    raise AssertionError("open_console was not reached")


def refused(argv: list[str]) -> str:
    """The message of the command line the parser refuses."""
    errors = io.StringIO()
    with (
        mock.patch.object(sys, "argv", ["satochip_journey.py", *argv]),
        mock.patch.object(sj, "open_console") as opened,
        contextlib.redirect_stderr(errors),
    ):
        with unittest.TestCase().assertRaises(SystemExit) as stopped:
            sj.main()
    opened.assert_not_called()
    return f"{stopped.exception.code}: {errors.getvalue().splitlines()[-1]}"


def asked_up_to_the_boot(options: list[str]) -> tuple[mock.Mock, mock.Mock]:
    """On a board: the port, and the wait for the boot report, then a stop."""
    port = mock.Mock()
    waited = mock.Mock(side_effect=Stopped)
    devices: list = []
    real = sj.j.Device

    def device(port, out, restart=None):
        devices.append(real(port, out, restart=restart))
        return devices[-1]

    with (
        tempfile.TemporaryDirectory() as out,
        mock.patch.object(sys, "argv", ["satochip_journey.py", *options, "--out", out]),
        mock.patch.object(sj, "open_console", return_value=(port, None)),
        mock.patch.object(sj.j, "Device", side_effect=device),
        mock.patch.object(sj, "wait_for_boot", waited),
        mock.patch.object(sj.j, "wait_for_boot", waited),
        contextlib.redirect_stdout(io.StringIO()),
    ):
        with unittest.TestCase().assertRaises(Stopped):
            sj.main()
        for made in devices:
            made.log.close()
    return port, waited


class TheConsoleOfTheJourneys(unittest.TestCase):
    def test_a_board_is_reset_over_its_console_before_the_journeys(self) -> None:
        port, waited = asked_up_to_the_boot(["--port", "rfc2217://host:4", "--only", "key"])
        port.send.assert_called_once_with("!reset")
        waited.assert_called_once_with(port, 120.0)

    def test_a_board_that_boots_already_is_waited_for_and_not_reset(self) -> None:
        port, waited = asked_up_to_the_boot(["--port", "rfc2217://host:4", "--booted", "--only", "key"])
        port.send.assert_not_called()
        waited.assert_called_once_with(port, 120.0)

    def test_a_board_is_its_console_opened_once_and_never_started_again(self) -> None:
        with mock.patch.object(sj, "SerialPort") as serial:
            port, restart = sj.open_console(Namespace(port="rfc2217://host:1", socket=None))
        self.assertIs(serial.return_value, port)
        serial.assert_called_once_with("rfc2217://host:1", 115200)
        self.assertIsNone(restart)

    def test_the_loopback_is_the_card_of_the_socket_and_starts_again(self) -> None:
        more = ["--wallet=real", "--smartcard=unix:/tmp/satochip.sock"]
        with mock.patch.object(sj, "LoopbackPort") as loop:
            port, restart = sj.open_console(Namespace(port=None, socket="/tmp/satochip.sock"))
            self.assertIs(loop.return_value, restart())
        self.assertEqual([mock.call("regtest", more=more)] * 2, loop.call_args_list)

    def test_the_command_line_of_a_board(self) -> None:
        with tempfile.TemporaryDirectory() as out:
            seen = how_far(["--port", "rfc2217://host:2", "--out", out, "--only", "key,sign"])
        self.assertEqual("rfc2217://host:2", seen["port"])
        self.assertIsNone(seen["socket"])
        self.assertFalse(seen["booted"])

    def test_neither_a_socket_nor_a_port_is_refused(self) -> None:
        self.assertEqual("2: satochip_journey.py: error: one of --socket (the loopback) or --port (a board)",
                         refused([]))

    def test_both_are_refused(self) -> None:
        self.assertEqual("2: satochip_journey.py: error: one of --socket or --port, not both",
                         refused(["--socket", "/tmp/s", "--port", "rfc2217://host:3"]))

    def test_booted_is_for_a_board(self) -> None:
        self.assertEqual("2: satochip_journey.py: error: --booted is for a board (--port)",
                         refused(["--socket", "/tmp/s", "--booted"]))


if __name__ == "__main__":
    unittest.main()
