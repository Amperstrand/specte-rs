#!/usr/bin/env python3
"""The debugger's batches of `hw_worker.py` against a bench host that is not there.

  .venv/bin/python rust/board/tools/test_hw_worker.py

`on_bench` is replaced by a function that writes down each command and answers as the bench
host would. Nothing is sent over ssh and no board is touched. So these are the words that go
to the bench host, in their order, and what the worker makes of the answer: not whether
`st-util` and `gdb-multiarch` answer so on a board. On the board, in the window of
2026-12-09, the batches that read DEMCR and the one that resets the board did answer as the
answers here say (report 5); the writing of `DBGMCU_CR` has not run on a board.
"""

from __future__ import annotations

import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import hw_worker  # noqa: E402

START = (
    f"nohup st-util --serial {hw_worker.STLINK} -n -p {hw_worker.GDB_PORT}"
    " >/dev/null 2>&1 </dev/null & sleep 2"
)
KILL = f"pkill -f 'st-util --serial {hw_worker.STLINK}' || true"
OPEN = (
    "gdb-multiarch -batch -ex 'target extended-remote localhost:42424'"
    f" -ex 'p/x *(unsigned int*){hw_worker.DEMCR}' -ex 'p/x $pc'"
)
REGISTER = f"*(unsigned int*){hw_worker.DBGMCU_CR}"
PUT_BACK = f" -ex 'p/x {REGISTER}' -ex 'set {REGISTER} = 0x0' -ex 'p/x {REGISTER}'"
DEMCR_READ = "- the debugger read DEMCR 0x1000000 with the core at 0x800d3c1"


def batch(commands: str) -> str:
    """The command the bench host gets for a batch of the debugger."""
    return f"{OPEN}{commands} -ex 'detach' 2>&1; {KILL}"


class Bench:
    """What was sent to the bench host, in order; each call is answered in turn."""

    def __init__(self, answers: list[str]) -> None:
        self.commands: list[str] = []
        self.answers = list(answers)

    def __call__(self, command: str) -> subprocess.CompletedProcess:
        self.commands.append(command)
        stdout = self.answers.pop(0) if self.answers else ""
        return subprocess.CompletedProcess([], 0, stdout, "")


def answered(answer: str):
    """The bench host answering `answer` to the batch, and a list of what the worker said."""
    bench = Bench(["", answer])
    said: list[str] = []
    first = mock.patch.object(hw_worker, "on_bench", bench)
    return bench, said, first, mock.patch.object(hw_worker, "say", said.append)


class TheReadingOfDemcr(unittest.TestCase):
    def test_the_words_sent_are_what_they_were(self) -> None:
        bench, said, first, second = answered("$1 = 0x1000000\n$2 = 0x800d3c1 <main+8>\n")
        with first, second:
            read = hw_worker.read_demcr()
        self.assertEqual(read, ("0x1000000", "0x800d3c1"))
        self.assertEqual(bench.commands, [START, batch(""), KILL])
        self.assertEqual(said, [DEMCR_READ])

    def test_a_debugger_that_cannot_read_says_so(self) -> None:
        _, said, first, second = answered("localhost:42424: Connection refused.\n")
        with first, second:
            read = hw_worker.read_demcr()
        self.assertIsNone(read)
        self.assertEqual(said, ["- the debugger could not read: localhost:42424: Connection refused."])


class TheRegisterPutBack(unittest.TestCase):
    ANSWER = "$1 = 0x1000000\n$2 = 0x800d3c1\n$3 = 0x7\n$4 = 0x0\n"

    def test_the_words_sent_read_write_and_read_again(self) -> None:
        bench, _, first, second = answered(self.ANSWER)
        with first, second:
            hw_worker.read_demcr_and_restore_dbgmcu_cr()
        self.assertEqual(bench.commands, [START, batch(PUT_BACK), KILL])

    def test_what_it_read_is_given_back_and_said(self) -> None:
        _, said, first, second = answered(self.ANSWER)
        with first, second:
            demcr, read = hw_worker.read_demcr_and_restore_dbgmcu_cr()
        self.assertEqual(demcr, ("0x1000000", "0x800d3c1"))
        self.assertEqual(read, {"before": "0x7", "written": "0x0", "after": "0x0", "restored": True})
        self.assertEqual(said, [DEMCR_READ, "- DBGMCU_CR read 0x7; it now reads 0x0: its reset value"])

    def test_a_register_already_at_its_reset_value(self) -> None:
        _, _, first, second = answered(self.ANSWER.replace("$3 = 0x7", "$3 = 0x0"))
        with first, second:
            _, read = hw_worker.read_demcr_and_restore_dbgmcu_cr()
        self.assertEqual((read["before"], read["restored"]), ("0x0", True))

    def test_a_register_that_does_not_take_the_value_is_said(self) -> None:
        _, said, first, second = answered(self.ANSWER.replace("$4 = 0x0", "$4 = 0x7"))
        with first, second:
            _, read = hw_worker.read_demcr_and_restore_dbgmcu_cr()
        self.assertEqual(read, {"before": "0x7", "written": "0x0", "after": "0x7", "restored": False})
        self.assertEqual(said[-1], "- DBGMCU_CR read 0x7; it now reads 0x7: NOT its reset value")

    def test_a_debugger_that_stops_at_the_register(self) -> None:
        answer = "$1 = 0x1000000\n$2 = 0x800d3c1\nCannot access memory at address 0xe0042004\n"
        _, said, first, second = answered(answer)
        with first, second:
            demcr, read = hw_worker.read_demcr_and_restore_dbgmcu_cr()
        self.assertEqual(demcr, ("0x1000000", "0x800d3c1"))
        self.assertIsNone(read)
        self.assertEqual(
            said,
            [DEMCR_READ, "- the debugger could not read DBGMCU_CR before and after: " + answer.strip()],
        )

    def test_a_debugger_that_cannot_read(self) -> None:
        _, said, first, second = answered("localhost:42424: Connection refused.\n")
        with first, second:
            demcr, read = hw_worker.read_demcr_and_restore_dbgmcu_cr()
        self.assertEqual((demcr, read), (None, None))
        self.assertEqual(said, ["- the debugger could not read: localhost:42424: Connection refused."])

    def test_st_util_is_stopped_when_the_batch_fails(self) -> None:
        sent: list[str] = []

        def failing(command: str) -> subprocess.CompletedProcess:
            sent.append(command)
            if len(sent) > 1:
                raise OSError("ssh went away")
            return subprocess.CompletedProcess([], 0, "", "")

        with (
            mock.patch.object(hw_worker, "on_bench", failing),
            mock.patch.object(hw_worker, "say"),
            self.assertRaises(OSError),
        ):
            hw_worker.read_demcr_and_restore_dbgmcu_cr()
        self.assertEqual(sent, [START, batch(PUT_BACK), KILL])


class AfterAWrite(unittest.TestCase):
    PUT_BACK_READ = "$1 = 0x1000000\n$2 = 0x800d3c1\n$3 = 0x7\n$4 = 0x0\n"
    RESET_READ = "$1 = 0x1000000\n$2 = 0x800d3c1\n$3 = 0x1000000\n"

    def test_after_openocd_both_readings_go_on_the_report(self) -> None:
        bench, _, first, second = answered(self.PUT_BACK_READ)
        report: dict = {}
        with first, second, mock.patch.object(hw_worker, "boot_on", return_value=True) as booted:
            up = hw_worker.up_after_the_write("openocd", None, None, {}, report)
        self.assertTrue(up)
        self.assertEqual(booted.call_count, 1)
        self.assertEqual(bench.commands, [START, batch(PUT_BACK), KILL])
        self.assertEqual(report["demcr_after_write"], ("0x1000000", "0x800d3c1"))
        self.assertEqual(report["dbgmcu_cr"], {"before": "0x7", "written": "0x0", "after": "0x0", "restored": True})

    def test_after_st_flash_the_debugger_resets_and_no_register_is_written(self) -> None:
        bench, _, first, second = answered(self.RESET_READ)
        report: dict = {}
        with first, second, mock.patch.object(hw_worker, "boot_on", return_value=True) as booted:
            up = hw_worker.up_after_the_write("st-flash", None, None, {}, report)
        self.assertTrue(up)
        self.assertEqual([call.args[3] for call in booted.call_args_list], [hw_worker.BOOT_ON_OWN_RESET])
        self.assertEqual(report, {})
        self.assertNotIn(hw_worker.DBGMCU_CR, " ".join(bench.commands))
        self.assertIn(hw_worker.SYSRESETREQ, bench.commands[1])

    def test_a_board_that_did_not_boot_is_reset_and_no_register_is_written(self) -> None:
        bench, _, first, second = answered(self.RESET_READ)
        report: dict = {}
        with first, second, mock.patch.object(hw_worker, "boot_on", side_effect=[False, True]) as booted:
            up = hw_worker.up_after_the_write("openocd", None, None, {}, report)
        self.assertTrue(up)
        waits = [call.args[3] for call in booted.call_args_list]
        self.assertEqual(waits, [hw_worker.BOOT_AFTER_WRITE, hw_worker.BOOT_ON_OWN_RESET])
        self.assertEqual(report, {})
        self.assertNotIn(hw_worker.DBGMCU_CR, " ".join(bench.commands))


if __name__ == "__main__":
    unittest.main()
