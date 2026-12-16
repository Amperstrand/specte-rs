#!/usr/bin/env python3
"""The debugger's batches of `hw_worker.py` against a bench host that is not there.

  .venv/bin/python rust/board/tools/test_hw_worker.py

`on_bench` is replaced by a function that writes down each command and answers as the bench
host would. Nothing is sent over ssh and no board is touched. So these are the words that go
to the bench host, in their order, and what the worker makes of the answer: not whether
`st-util` and `gdb-multiarch` answer so on a board. On the board, in the window of
2026-12-09, the batches that read DEMCR and the one that resets the board did answer as the
answers here say (report 5), the batch that puts `DBGMCU_CR` back did too (#100), and the
first contact under reset reached a board at `0x0` (#113).
"""

from __future__ import annotations

import ast
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import hw_worker  # noqa: E402
import journey  # noqa: E402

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
REACH = (
    "openocd -f interface/stlink.cfg -c 'transport select hla_swd' -f target/stm32f4x.cfg"
    " -c 'reset_config srst_only srst_nogate connect_assert_srst'"
    " -c 'init; reset halt; resume; shutdown' 2>&1"
)
DETECTED = "Info : [stm32f4x.cpu] Cortex-M4 r0p1 processor detected"
REACHED = "- OpenOCD reached the board under reset, reset it and let it run"
NOT_REACHED = (
    "- OpenOCD did not reach the board under reset: Open On-Chip Debugger 0.12.0"
    " | Warn : target stm32f4x.cpu examination failed | Error: Target not examined yet"
)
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


class BeforeStFlashReads(unittest.TestCase):
    """The board reached under reset by OpenOCD before `st-flash` reads the flash."""
    YES = f"Open On-Chip Debugger 0.12.0\n{DETECTED}\nshutdown command invoked\n"
    NO = (
        "Open On-Chip Debugger 0.12.0\nWarn : target stm32f4x.cpu examination failed\n"
        "Error: Target not examined yet\n"
    )
    SHA = "0" * 64
    NAME = "/opt/bench/backups/specte-before-20261209-194716.bin"
    READ = (
        f"sudo -n st-flash --serial {hw_worker.STLINK} read {NAME} {hw_worker.FLASH} {hw_worker.FLASH_BYTES} 2>&1"
        " | tail -3"
    )

    def reached(self, answer: str) -> tuple[Bench, list[str], bool]:
        bench = Bench([answer])
        said: list[str] = []
        with mock.patch.object(hw_worker, "on_bench", bench), mock.patch.object(hw_worker, "say", said.append):
            reached = hw_worker.reach_the_board()
        return bench, said, reached

    def test_the_words_sent_reach_under_reset_and_let_it_run(self) -> None:
        bench, said, reached = self.reached(self.YES)
        self.assertTrue(reached)
        self.assertEqual(bench.commands, [REACH])
        self.assertEqual(said, [REACHED])
        self.assertNotIn("program", REACH)

    def test_a_board_that_is_not_reached_is_said(self) -> None:
        bench, said, reached = self.reached(self.NO)
        self.assertFalse(reached)
        self.assertEqual(bench.commands, [REACH])
        self.assertEqual(said, [NOT_REACHED])

    def read_the_flash(self, answer: str) -> tuple[Bench, list[str], dict]:
        bench = Bench([answer, "st-flash 1.8.0\n", f"{self.SHA}  {self.NAME}\n", "2097152\n"])
        said: list[str] = []
        with mock.patch.object(hw_worker, "on_bench", bench), mock.patch.object(hw_worker, "say", said.append):
            read = hw_worker.backup_flash("20261209-194716")
        return bench, said, read

    def test_the_flash_is_read_after_the_board_was_reached(self) -> None:
        bench, said, read = self.read_the_flash(self.YES)
        self.assertEqual(
            bench.commands,
            [
                REACH,
                self.READ,
                f"sudo -n sha256sum {self.NAME} 2>/dev/null",
                f"sudo -n stat -c %s {self.NAME} 2>/dev/null",
            ],
        )
        self.assertEqual(read, {"file": f"{hw_worker.BENCH}:{self.NAME}", "bytes": 2097152, "sha256": self.SHA})
        self.assertEqual(said, [REACHED])

    def test_when_the_board_is_not_reached_the_flash_is_read_all_the_same(self) -> None:
        bench, said, read = self.read_the_flash(self.NO)
        self.assertEqual(bench.commands[1], self.READ)
        self.assertEqual(said, [NOT_REACHED])
        self.assertEqual(read["bytes"], 2097152)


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


def arguments_the_journeys_read() -> set[str]:
    """Every `args.<name>` the module of the journeys reads."""
    tree = ast.parse(Path(journey.__file__).read_text(encoding="utf-8"))
    return {
        node.attr
        for node in ast.walk(tree)
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "args"
    }


class TheJourneysTheWorkerRuns(unittest.TestCase):
    """What the worker hands `journey.run` once the board is up.

    Before 2026-12-16 the worker handed the journeys its own options, with four values changed;
    `card` was not among them, and the journeys read it first, so every run of the worker with
    the journeys stopped on the board (`AttributeError: 'Namespace' object has no attribute
    'card'`, after the board had been driven for a minute).
    """

    def test_every_argument_the_journeys_read_is_on_their_command_line(self) -> None:
        given = vars(journey.board_arguments("rfc2217://host:1", "board.bin", "out"))
        self.assertEqual(set(), arguments_the_journeys_read() - set(given))

    def test_what_the_worker_knows_is_on_it_and_nothing_of_a_loopback(self) -> None:
        with tempfile.TemporaryDirectory() as out:
            given = journey.board_arguments("rfc2217://host:2", "board.bin", out, True, "/where/bitcoind")
        self.assertEqual("rfc2217://host:2", given.port)
        self.assertEqual(Path("board.bin"), given.image)
        self.assertEqual(Path(out), given.out)
        self.assertTrue(given.no_core)
        self.assertEqual("/where/bitcoind", given.bitcoind)
        self.assertFalse(given.booted or given.loopback or given.real or given.card)
        self.assertIsNone(given.probe)

    def test_a_run_with_the_journeys_hands_them_that_and_not_the_options_of_the_worker(self) -> None:
        seen = {}

        def run(args, port):
            seen.update(args=vars(args), port=port)
            return {"ok": True}

        with tempfile.TemporaryDirectory() as out:
            argv = ["hw_worker.py", "--image", "board.bin", "--out", out, "--as", "specte-rs#t~est=1m~t"]
            with (
                mock.patch.object(sys, "argv", argv),
                mock.patch("importlib.util.find_spec", return_value=True),
                mock.patch.object(hw_worker, "image_identity", return_value={"crc32": "0x1"}),
                mock.patch.object(hw_worker, "labgrid"),
                mock.patch.object(hw_worker, "console_url", return_value="rfc2217://host:3"),
                mock.patch.object(hw_worker, "SerialPort"),
                mock.patch.object(hw_worker.journey, "Device"),
                mock.patch.object(hw_worker, "bring_up"),
                mock.patch.object(hw_worker.journey, "run", side_effect=run),
            ):
                self.assertEqual(0, hw_worker.main())
            report = json.loads((Path(out) / "board.json").read_text(encoding="utf-8"))
        self.assertEqual("rfc2217://host:3", seen["args"]["port"])
        self.assertNotIn("identity", seen["args"])
        self.assertEqual(set(), arguments_the_journeys_read() - set(seen["args"]))
        self.assertEqual({"ok": True}, report["journey"])


if __name__ == "__main__":
    unittest.main()
