#!/usr/bin/env python3
"""Independent tests for the source of codes of the loopback (`scanner_source.py`) and the road
it gives to the journey `qr-sign`: the framing of what a host writes to the port, the reading
of what the console says of a code, what `journey.py` makes of `--via scanner`, and the journey
for real, in its three legacy forms, on the loopback of the host, judged by Core.

    PYTHONDONTWRITEBYTECODE=1 .venv/bin/python rust/board/tools/test_scanner_sign.py

Nothing here touches a board: the module of the camera host, its UART and its driver are the
firmware's (`gm65-scanner`, `firmware/src/gm65.rs`) and are not run. What runs is the loopback
(`usb_wire.loopback_program`: built already) with the arm the firmware's loop has for a frame
(`Scanner::read`), and the device's own lines for it.
"""

from __future__ import annotations

import argparse
import contextlib
import io
import json
import os
import re
import shutil
import socket
import sys
import tempfile
import threading
import time
import unittest
from collections import deque
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import console  # noqa: E402
import journey  # noqa: E402
import qr_sign  # noqa: E402
import scanner_source  # noqa: E402
import usb_wire  # noqa: E402
from scanner_source import FLAG, Source, SourceError, address_of, line_of, said_of  # noqa: E402

CODE = "p1of2 cHNidP8BAAA="
THE_LIMIT_OF_A_SCAN = 4000  # `MAX_FRAME_BYTES`, rust/model/src/qrhost.rs


class TheFraming(unittest.TestCase):
    """What goes to the port for a code, and where."""

    def test_a_code_is_its_utf8_and_one_end_of_line(self) -> None:
        self.assertEqual(line_of(CODE), CODE.encode("ascii") + b"\n")
        self.assertEqual(line_of("é"), b"\xc3\xa9\n", "any bytes but the end of line are the port's to read")
        self.assertEqual(line_of("code\r"), b"code\r\n", "a carriage return is a byte of the code, for the device to trim")
        with self.assertRaisesRegex(SourceError, "end of line"):
            line_of("two\ncodes")

    def test_the_address_is_a_host_and_a_port(self) -> None:
        self.assertEqual(address_of("127.0.0.1:7101"), ("127.0.0.1", 7101))
        self.assertEqual(address_of(":7101"), ("127.0.0.1", 7101))
        self.assertEqual(address_of("localhost:7101"), ("localhost", 7101))
        self.assertEqual(str(Source("127.0.0.1:7101")), "127.0.0.1:7101")
        for not_an_address in ("7101", "host:x", "host:0", "host:70000", ""):
            with self.subTest(not_an_address=not_an_address), self.assertRaisesRegex(SourceError, "not HOST:PORT"):
                address_of(not_an_address)

    def test_the_port_reads_what_the_source_writes_and_nothing_more(self) -> None:
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            listener.listen(4)
            address = listener.getsockname()
            Source(f"{address[0]}:{address[1]}").show(CODE)
            conn, _ = listener.accept()
            with conn:
                conn.settimeout(10)
                came = b""
                while chunk := conn.recv(65536):
                    came += chunk
            self.assertEqual(came, line_of(CODE), "the code, its end of line, and the connection closed after it")
            listener.settimeout(0.3)
            with self.assertRaises(socket.timeout):
                listener.accept()  # one connection per code

    def test_where_nothing_listens_the_source_says_so(self) -> None:
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            gone = probe.getsockname()
        with self.assertRaisesRegex(SourceError, "could not be written"):
            Source(f"{gone[0]}:{gone[1]}").show(CODE)

    def test_the_example_reads_the_flag_and_holds_twice_what_a_scan_takes(self) -> None:
        examples = HERE.parent / "device" / "examples" / "loopback"
        self.assertEqual(FLAG, "--scanner")
        self.assertEqual(journey.SCANNER_FLAG, FLAG)
        self.assertIn('strip_prefix("--scanner=")', (examples / "common.rs").read_text(encoding="utf-8"))
        said = re.search(r"pub const LIMIT: usize = ([0-9 *]+);", (examples / "scanner.rs").read_text(encoding="utf-8"))
        self.assertIsNotNone(said, "the limit of the port is said as a constant")
        limit = eval(said.group(1), {"__builtins__": {}})  # digits and the operators of arithmetic, as the regex admits
        self.assertGreaterEqual(limit, 2 * THE_LIMIT_OF_A_SCAN)


class FakeConsole:
    """The console of a fake device: what it has to say, a line at a time, then silence; and
    what was sent to it."""

    def __init__(self):
        self.lines: deque[bytes] = deque()
        self.sent: list[str] = []

    def tell(self, event: dict) -> None:
        self.lines.append(json.dumps(event).encode("utf-8"))

    def readline(self) -> bytes | None:
        if self.lines:
            return self.lines.popleft()
        time.sleep(0.01)
        return None

    def send(self, line: str) -> None:
        self.sent.append(line)

    def close(self) -> None:
        pass


class FakeDevice:
    """A device of no port but a console, and a log of what was said."""

    def __init__(self):
        self.port = FakeConsole()
        self.screen: dict | None = None
        self.said: list[str] = []

    def say(self, text: str) -> None:
        self.said.append(text)


class TheAnswer(unittest.TestCase):
    """What the tool reads of a code it wrote: the event of the scanner first, the lines of the
    session, to its acknowledgement. The side of the device on the port is a listener of the
    test, which tells the console what the device would."""

    def setUp(self) -> None:
        self.device = FakeDevice()
        self.read: list[bytes] = []
        listener = socket.socket()
        listener.bind(("127.0.0.1", 0))
        listener.listen(4)
        self.address = listener.getsockname()
        self.source = Source(f"{self.address[0]}:{self.address[1]}")
        self.addCleanup(listener.close)

        def serve() -> None:
            while True:
                try:
                    conn, _ = listener.accept()
                except OSError:
                    return
                with conn:
                    conn.settimeout(10)
                    came = b""
                    while not came.endswith(b"\n"):
                        chunk = conn.recv(65536)
                        if not chunk:
                            break
                        came += chunk
                    self.read.append(came)
                    self.device_says(came)

        threading.Thread(target=serve, daemon=True).start()

    def device_says(self, came: bytes) -> None:
        """What the device says of a code: overridden by a test that needs another answer."""

    def test_the_console_says_of_the_code_and_the_acknowledgement_ends_it(self) -> None:
        code = "UR:BYTES/1of2/lx-eh"
        told = [
            {"event": "scanner", "frame": 7, "bytes": len(code)},
            {"event": "screen", "template": "progress", "title": "Scanning...", "message": "Point scanner to the QR code",
             "buttons": [{"text": "Cancel", "value": None}]},
            {"event": "ack", "cmd": "qr", "ok": True, "part": 1, "of": 2, "seq": 12},
        ]
        self.device.port.lines.append(b"scanner: a source of frames on 127.0.0.1:1, reading")  # a line of the boot, still unread
        self.device_says = lambda came: [self.device.port.tell(event) for event in told]
        events, ack = said_of(self.device, self.source, code, 5.0)
        self.assertEqual(events, told)
        self.assertEqual(ack, told[-1])
        self.assertEqual(self.device.screen, told[1])
        self.assertEqual(self.read, [line_of(code)])
        self.assertEqual(self.device.port.sent, [], "no line goes to the console: the device hears of the code from its scanner alone")
        self.assertTrue(self.device.said[0].startswith(f"> scanner: {len(code)} bytes, "), self.device.said[0])
        self.assertTrue(self.device.said[1].startswith("< scanner: a source of frames"), "the plain line is logged")
        self.assertTrue(all(said.startswith("< ") for said in self.device.said[1:]), self.device.said)

    def test_a_frame_the_device_refuses_comes_as_the_device_says_it(self) -> None:
        long = "x" * (THE_LIMIT_OF_A_SCAN + 1)
        refused = {"event": "ack", "cmd": "qr", "ok": False, "refused": "too long", "error": "Something unexpected happened..."}
        told = [{"event": "scanner", "frame": 1, "bytes": len(long)},
                {"event": "screen", "template": "alert", "title": "Error!", "message": refused["error"]}, refused]

        def device_says(came: bytes) -> None:
            self.assertEqual(came, line_of(long), "the port holds a frame beyond what a scan takes")
            for event in told:
                self.device.port.tell(event)

        self.device_says = device_says
        events, ack = said_of(self.device, self.source, long, 5.0)
        self.assertEqual((events, ack), (told, refused))

    def test_silence_is_an_error_naming_the_time(self) -> None:
        with self.assertRaisesRegex(SourceError, r"said nothing of a code .* in 0\.3 s"):
            said_of(self.device, self.source, CODE, 0.3)
        self.assertEqual(self.read, [line_of(CODE)])


class TheJourney(unittest.TestCase):
    """`run_journey` without a source, and the journey function of `journey.py` without one."""

    def test_without_a_source_the_journey_says_why(self) -> None:
        with tempfile.TemporaryDirectory(prefix="specte-scanner-sign-") as td:
            out = Path(td)
            record = qr_sign.run_journey(None, None, out, "73c5da0a", "tpubtest", via="scanner")
            self.assertEqual(record["via"], "scanner")
            self.assertIn(FLAG, record["error"])
            self.assertIn("not started with", record["error"])
            road = qr_sign.run_journey(None, None, out, "73c5da0a", "tpubtest", via="carrier pigeon")
            self.assertIn("no road", road["error"])
            # a loopback started without the source: the journey of `journey.py` says so before it begins
            device = argparse.Namespace(port=argparse.Namespace(child=argparse.Namespace(args=["loopback", "regtest", "--wallet=real"])))
            self.assertIsNone(journey.scanner_of(device))
            with self.assertRaisesRegex(journey.JourneyError, FLAG):
                journey.journey_qr_sign(device, object(), out, via="scanner")


class JourneyRegistration(unittest.TestCase):
    """`qr-sign` takes `--via scanner`, and only then does the loopback get its source of codes."""

    def test_qr_sign_is_registered_and_the_road_is_a_flag_of_its_own(self) -> None:
        self.assertIn("qr-sign", journey.PROBES)
        self.assertTrue(callable(journey.journey_qr_sign))
        self.assertEqual(journey.SCANNER_FLAG, "--scanner")

    def test_the_loopback_has_its_source_for_the_scanner_road_alone(self) -> None:
        with tempfile.TemporaryDirectory(prefix="specte-scanner-sign-") as td:
            args = argparse.Namespace(real=True, card=False, probe="qr-sign", via="scanner", out=Path(td))
            more = journey.loopback_more(args)
            self.assertEqual(more[0], "--wallet=real")
            self.assertEqual(more[1][:len(FLAG) + len("=127.0.0.1:"):], f"{FLAG}=127.0.0.1:")
            host, port = address_of(more[1].split("=", 1)[1])
            with socket.socket() as probe:  # the port was taken free, and left free for the device
                probe.bind((host, port))
            for other in (argparse.Namespace(real=True, card=False, probe="qr-sign", via="console", out=Path(td)),
                          argparse.Namespace(real=True, card=False, probe="qr-sign", out=Path(td)),  # no `via`: as console
                          argparse.Namespace(real=True, card=False, probe="usb-sign", via="scanner", out=Path(td)),
                          argparse.Namespace(real=False, card=True, probe=None, out=Path(td))):
                self.assertFalse(any(arg.startswith(FLAG) for arg in journey.loopback_more(other)), other.probe)

    def test_the_source_is_read_from_the_command_the_loopback_runs_with(self) -> None:
        class RunWith:
            def __init__(self, *args):
                self.child = argparse.Namespace(args=["loopback", "regtest", *args])

        self.assertEqual(journey.scanner_of(argparse.Namespace(port=RunWith("--wallet=real", "--scanner=127.0.0.1:8790"))), "127.0.0.1:8790")
        self.assertIsNone(journey.scanner_of(argparse.Namespace(port=RunWith("--wallet=real", "--usb=127.0.0.1:8789"))))
        self.assertIsNone(journey.scanner_of(argparse.Namespace(port=None)), "a board")

    def test_where_nothing_is_built_the_journey_skips_and_no_program_named_cargo_host_run_is_launched(self) -> None:
        """#547: `the_loopback()` answers the string `cargo host-run` where no loopback is built and
        cargo is there. Named in `SPECTE_LOOPBACK`, which is read as the path of a binary already
        built, it was launched as a program of that name."""
        # nothing built, no variable in the environment, and cargo on the PATH
        with mock.patch.dict(os.environ, {}, clear=True), mock.patch.object(usb_wire, "loopback_program", return_value=None), mock.patch("shutil.which", return_value="/usr/bin/cargo"), mock.patch.object(console.subprocess, "Popen") as popen:
            with self.assertRaisesRegex(unittest.SkipTest, "no loopback is built: build it with"):
                name_the_loopback_for_the_port()
            self.assertNotIn("SPECTE_LOOPBACK", os.environ, "nothing is named for the port to launch")
            journey.LoopbackPort("regtest", more=["--wallet=real"])  # had a test of the journey gone on to its device
        self.assertEqual(popen.call_args.args[0][:2], ["cargo", "host-run"], "the port's own command, a list: never a program named `cargo host-run`")

    def test_main_refuses_the_road_where_it_does_not_go(self) -> None:
        for argv, said in (
            (["--loopback", "--real", "--journey", "usb-sign", "--via", "scanner"], "--via is only for --journey qr-sign"),
            (["--port", "/dev/null", "--journey", "qr-sign", "--via", "scanner"], "--via scanner is for --loopback with --real"),
            (["--loopback", "--real", "--journey", "qr-sign", "--via", "carrier pigeon"], "invalid choice"),
        ):
            with self.subTest(argv=argv):
                err = io.StringIO()
                with contextlib.redirect_stderr(err), mock.patch.object(sys, "argv", ["journey.py", *argv]):
                    with self.assertRaises(SystemExit) as stopped:
                        journey.main()
                self.assertEqual(stopped.exception.code, 2)
                self.assertIn(said, err.getvalue())


def name_the_loopback_for_the_port() -> None:
    """`SPECTE_LOOPBACK` names the loopback of the journey, built already; `unittest.SkipTest` where
    none is. Not `the_loopback()`'s answer: where nothing is built and cargo is there that is the
    string `cargo host-run`, which the port launches as a program (#547). The port would build the
    loopback itself where nothing is named, but only in the 120 s `a_device` gives it to come up:
    whether the journey ran would hang on how long a build takes, so it runs where the loopback is
    built, and says so where it is not."""
    built = usb_wire.loopback_program()
    if built is None:
        raise unittest.SkipTest("no loopback is built: build it with `cd rust/board && cargo host-test -p "
                                "specte-device --no-run`, or name one in SPECTE_LOOPBACK")
    os.environ["SPECTE_LOOPBACK"] = built


class TheJourneyOnTheLoopback(unittest.TestCase):
    """The journey for real: the loopback of the host with the real wallet, and Core judging.
    Runs where the loopback is built, the tree of the legacy is, and `bitcoind`, `qrencode`
    and `zbarimg` are; skipped, saying so, where one of them is not."""

    @classmethod
    def setUpClass(cls) -> None:
        name_the_loopback_for_the_port()
        if not (qr_sign.LEGACY_ROOT / "src" / "qrencoder.py").is_file():
            raise unittest.SkipTest(f"legacy tree not found at {qr_sign.LEGACY_ROOT}")
        for tool in ("bitcoind", "qrencode", "zbarimg", "tesseract"):
            if not shutil.which(tool):
                raise unittest.SkipTest(f"{tool} is required")

    def a_device(self, work: Path, with_a_source: bool):
        """The loopback up to its main menu, its key typed on the way; `None` where it has no source."""
        more = ["--wallet=real"]
        source = None
        if with_a_source:
            source = f"127.0.0.1:{usb_wire.a_free_port()[1]}"
            more.append(f"{FLAG}={source}")
        port = journey.LoopbackPort("regtest", more=more)
        self.addCleanup(port.close)
        device = journey.Device(port, work)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertTrue(console.wait_for_boot(port, 120.0), "the loopback came up")
        journey.unlock_with(device, journey.TEST_WORDS)
        return device, source

    def a_core(self):
        core = journey.Core(shutil.which("bitcoind"))
        self.addCleanup(core.stop)
        return core

    def test_the_three_forms_through_the_source_judged_by_core(self) -> None:
        with tempfile.TemporaryDirectory(prefix="specte-scanner-sign-") as td:
            work = Path(td)
            device, source = self.a_device(work, with_a_source=True)
            identity = device.control("!identity")
            self.assertIs(identity.get("scanner"), True, "the device says its scanner reads codes")
            self.assertEqual(journey.scanner_of(device), source)
            self.assertIn("scanner: a source of frames on", (work / "console.log").read_text(encoding="utf-8"))
            record = journey.journey_qr_sign(device, self.a_core(), work, via="scanner")
            self.assertTrue(journey.passed(record), f"{record.get('error')} {[k for k, ok in record['checks'].items() if not ok]}")
            self.assertEqual((record["via"], list(record["forms"])), ("scanner", list(qr_sign.FORMATS)))
            for fmt, form in record["forms"].items():
                numbers = [said["frame"] for said in form["the_scanner_says"]]
                self.assertEqual(numbers, list(range(numbers[0], numbers[0] + form["codes"])), fmt)
                self.assertEqual(form["the_scanner_at_the_end"]["read"], numbers[-1], f"{fmt}: the device counts on from one form to the next")
                self.assertEqual(record["checks"][f"{fmt}: the_device_says_of_each_code_it_reads"], True)
                self.assertEqual(record["checks"][f"{fmt}: the_device_counts_the_codes_it_read"], True)
            console = (work / "console.log").read_text(encoding="utf-8")
            self.assertEqual(console.count("> scanner:"), sum(form["codes"] for form in record["forms"].values()))
            self.assertNotIn('"cmd": "qr"', console, "no code went over the console line")

    def test_the_console_road_still_passes_and_says_nothing_of_a_scanner(self) -> None:
        with tempfile.TemporaryDirectory(prefix="specte-scanner-sign-") as td:
            work = Path(td)
            device, source = self.a_device(work, with_a_source=False)
            self.assertIsNone(source)
            self.assertIsNone(journey.scanner_of(device))
            self.assertNotIn("scanner", device.control("!identity"))
            self.assertNotIn("scanner:", (work / "console.log").read_text(encoding="utf-8"))
            record = journey.journey_qr_sign(device, self.a_core(), work, formats=("text",))
            self.assertTrue(journey.passed(record), f"{record.get('error')} {[k for k, ok in record['checks'].items() if not ok]}")
            self.assertEqual((record["via"], list(record["forms"])), ("console", ["text"]))
            self.assertEqual([name for name in record["checks"] if "scanner" in name or "code_it_reads" in name], [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
