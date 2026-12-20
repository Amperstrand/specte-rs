#!/usr/bin/env python3
"""The wire of Specter-DIY at the port of the Rust device (#138, the serial road).

  .venv/bin/python -m unittest discover -s rust/board/tools -p 'test_usb_wire.py'

The port is the loopback of the device crate with `--usb` (`usb_wire.Port`). What is held
against it:

- the vectors of the oracle (`rust/board/device/tests/wire_vectors.json`): the same writes, and
  the bytes the legacy simulator wrote, case by case. Where the port writes something else it
  is a known difference with its issue, said in the vectors; a difference that is new fails;
- the wire cannot confirm: a `sign` over it is acknowledged and then waits for a tap on the
  console, answers `error: User cancelled` on `Cancel` and the PSBT on `Confirm`, and a line
  that carries a confirm label is a request like any other;
- the console is not on the wire: `!fb`, `!identity`, `!wipe`, `quit`, a JSON line and
  `set_mnemonic` are commands no app of the legacy knows, and the device stays as it was;
- a closed device answers what the model answers (#147), in the legacy's framing;
- the legacy's own serial client (`hwidevice.py` of the oracle tree) speaks to the port through
  a pseudo-terminal that `socat` bridges to it.

The first class needs no device. The others need the loopback (built, or cargo on the PATH);
the two that sign need a node of Bitcoin Core too (`bitcoind`, `bitcoin-cli` on the PATH); each
is skipped with what it needs when that is not there. The serial-port test needs `socat`,
`pyserial` (requirements.txt), the oracle tree (`SPECTER_LEGACY_ROOT`, or
`~/specte-virt/ref/simulator-root` on ai-legion-small) and `hwilib`, which comes with the `hwi`
package of PyPI and is not in requirements.txt: this test alone imports it, through
`hwidevice.py`.

Every key is the test mnemonic of the stories, every transaction is made by a regtest node of
the test and dies with it. No board is touched.
"""

from __future__ import annotations

import contextlib
import importlib
import importlib.util
import io
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import warnings
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import journey  # noqa: E402
import loopback_console  # noqa: E402
import usb_wire  # noqa: E402

ROOT = HERE.parents[2]
EXAMPLE = HERE.parents[0] / "device" / "examples" / "loopback.rs"
VECTORS = HERE.parents[0] / "device" / "tests" / "wire_vectors.json"
FINGERPRINT = journey.TEST_FINGERPRINT
# a second mnemonic of twelve words (a public vector): the key must not become it
OTHER_WORDS = "legal winner thank year wave sausage worth useful legal winner thank yellow"
ACK = usb_wire.text(usb_wire.ACK)


def vectors() -> dict:
    return json.loads(VECTORS.read_text(encoding="utf-8"))


def example_sources() -> str:
    """The example and the modules under the directory of its name (`examples/loopback/*.rs`),
    where its arguments are read since #293: nothing outside that directory."""
    files = [EXAMPLE]
    modules = EXAMPLE.with_suffix("")
    if modules.is_dir():
        files.extend(sorted(modules.rglob("*.rs")))
    return "\n".join(path.read_text(encoding="utf-8") for path in files)


def legacy_root() -> Path | None:
    """The oracle tree: the one named, the one of ai-legion-small, the one of the harness."""
    named = os.environ.get("SPECTER_LEGACY_ROOT")
    places = (named, os.path.expanduser("~/specte-virt/ref/simulator-root"), "/root/src/specter-diy")
    return next((Path(place) for place in places if place and (Path(place) / "hwidevice.py").is_file()), None)


def what_came(sock: socket.socket, seconds: float) -> bytes:
    """All that is on the connection, waited for `seconds` at most; the connection stays open."""
    came = b""
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        try:
            data = sock.recv(65536)
            if not data:
                break
            came += data
        except BlockingIOError:
            time.sleep(0.02)
    return came


class TheConsoleTool(unittest.TestCase):
    """`loopback_console.py --usb`: one argument, one call."""

    def test_usb_adds_the_address_after_the_wallet_flag(self) -> None:
        self.assertEqual(
            loopback_console.command_for(Path("/x/loopback"), True, usb="127.0.0.1:8789"),
            ["/x/loopback", "--wallet=recorded", "--usb=127.0.0.1:8789"],
        )
        self.assertEqual(
            loopback_console.command_for(None, False, usb="127.0.0.1:8790", build=lambda: ["/built"]),
            ["/built", "--usb=127.0.0.1:8790"],
        )
        self.assertEqual(loopback_console.command_for(Path("/x/loopback"), False), ["/x/loopback"])

    def test_the_example_reads_the_flag_the_tool_writes(self) -> None:
        self.assertIn(f'arg.strip_prefix("{loopback_console.USB_FLAG}=")', example_sources())

    def test_an_address_in_use_is_told_apart_from_a_free_one(self) -> None:
        with socket.socket() as held:
            held.bind(("127.0.0.1", 0))
            held.listen(1)
            address = f"127.0.0.1:{held.getsockname()[1]}"
            self.assertTrue(loopback_console.usb_taken(address))
        self.assertFalse(loopback_console.usb_taken(address))

    def test_an_address_a_device_left_closing_is_not_taken(self) -> None:
        """After a device starts over, the connection a host held is still closing on the
        device's side (TIME_WAIT, a minute on Linux). The address must read as free then, as it
        does to the listener of the loopback itself, or the next device comes up without its
        wire (the finding of the review of #178)."""
        listener = socket.socket()
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)
        address = f"127.0.0.1:{listener.getsockname()[1]}"
        host = socket.create_connection(listener.getsockname())
        device, _ = listener.accept()
        device.close()  # the device closes first: its side is the one that lingers
        listener.close()
        time.sleep(0.3)
        with socket.socket() as plain:
            with self.assertRaises(OSError, msg="the address is still in use for a plain bind"):
                plain.bind((address.rsplit(":", 1)[0], int(address.rsplit(":", 1)[1])))
        self.assertFalse(loopback_console.usb_taken(address), "free for the next device")
        host.close()

    def test_a_device_that_finds_the_wire_taken_comes_up_without_it_and_says_so(self) -> None:
        with socket.socket() as held, tempfile.TemporaryDirectory(prefix="usb-wire-tool-") as tmp:
            held.bind(("127.0.0.1", 0))
            held.listen(1)
            address = f"127.0.0.1:{held.getsockname()[1]}"
            stand_in = Path(tmp) / "says-its-arguments-and-waits.py"
            stand_in.write_text("import json, sys, time\n"
                                "print(json.dumps(sys.argv[1:]), flush=True)\n"
                                "sys.stdin.buffer.read(1)\ntime.sleep(30)\n")
            dev = loopback_console.Device([sys.executable, str(stand_in), "--wallet=real",
                                           f"{loopback_console.USB_FLAG}={address}"])
            try:
                said: list[str] = []
                printed = io.StringIO()
                with contextlib.redirect_stdout(printed):
                    loopback_console.up(dev, "device up", said.append)
                self.assertEqual(dev.without_wire, f"without its wire, {address} is taken by another device")
                self.assertEqual(said, [f"device up (1), {dev.without_wire}"])
                self.assertEqual(printed.getvalue(), f"usb: a device came up {dev.without_wire}\n",
                                 "said where the user reads the address of the wire")
                line = b""
                deadline = time.monotonic() + 10
                while b"\n" not in line and time.monotonic() < deadline:
                    chunk = dev.read()
                    line += chunk if chunk else b""
                    time.sleep(0.02)
                self.assertEqual(json.loads(line.decode()), ["--wallet=real"], "no flag of the wire")
            finally:
                dev.end()
            # and the address is the one that listens on it
            self.assertTrue(loopback_console.usb_taken(address))

    def test_the_wire_is_back_after_the_device_starts_over(self) -> None:
        """The console tool as the README gives it, with a host that holds its connection of
        the wire across a `!reset`: the device that comes after listens on the same address.
        Before the probe of the address took `SO_REUSEADDR`, the connection still closing read
        as a listener, and the next device came up without its wire (the review of #178)."""
        loopback = usb_wire.the_loopback()
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            console_port = probe.getsockname()[1]
        wire_port = usb_wire.a_free_port()[1]
        wire_address = ("127.0.0.1", wire_port)
        tool = subprocess.Popen(
            [sys.executable, loopback_console.__file__, "--loopback", loopback, "--usb",
             f"127.0.0.1:{wire_port}", "--port", str(console_port)],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        console = held = again = None
        try:
            self.assertEqual([tool.stdout.readline().decode() for _ in range(2)],
                             [f"socket://127.0.0.1:{console_port}\n", f"usb=127.0.0.1:{wire_port}\n"])

            def up_to_a_screen(console: socket.socket) -> bytes:
                came = b""
                while b'"event":"screen"' not in came:
                    came += console.recv(65536)
                return came

            console = socket.create_connection(("127.0.0.1", console_port), timeout=20)
            self.assertIn(b"console up", up_to_a_screen(console))
            held = socket.create_connection(wire_address, timeout=20)  # the host that holds it
            held.setblocking(False)
            held.sendall(b"\r\n")  # the empty command: answered on a closed device too
            self.assertEqual(what_came(held, 5), b"ACK\r\n\r\n")
            console.sendall(b"!reset\n")
            self.assertIn(b'"cmd":"!reset"', up_to_a_screen(console))
            again = socket.create_connection(wire_address, timeout=20)  # the device that came after
            again.setblocking(False)
            again.sendall(b"\r\n")
            self.assertEqual(what_came(again, 5), b"ACK\r\n\r\n")
        finally:
            for open_ in (again, held, console):
                if open_ is not None:
                    open_.close()
            tool.terminate()
            try:
                rest = tool.stdout.read()
                tool.stdout.close()
                tool.wait(timeout=10)
            except (subprocess.TimeoutExpired, ValueError, OSError):
                tool.kill()
                tool.wait()
                rest = b"(the tool did not end on SIGTERM)"
        self.assertNotIn(b"without its wire", rest, rest.decode("utf-8", "replace"))


class WithAPort:
    """A port of the loopback, at its main menu unless the test says otherwise."""

    real = False
    to_the_menu = True

    @classmethod
    def setUpClass(cls) -> None:
        usb_wire.the_loopback()  # says SkipTest when there is none
        cls.scratch = tempfile.TemporaryDirectory(prefix="usb-wire-test-")
        cls.addClassCleanup(cls.scratch.cleanup)
        # a class that says so has the camera host behind a socket beside the wire
        cls.scanner_address = usb_wire.a_free_port() if getattr(cls, "scanner", False) else None
        cls.port = usb_wire.Port(usb_wire.a_free_port(), real=cls.real, out=Path(cls.scratch.name),
                                 scanner=cls.scanner_address)
        # a cleanup of the class runs when setUpClass fails after this line too: the loopback
        # and its wire do not outlive the class, whatever happens next
        cls.addClassCleanup(cls.port.close)
        if cls.to_the_menu:
            cls.port.to_the_menu()

    def asks(self, request: bytes, tap: str | None = None) -> list[str]:
        """The request on the wire; said: the exchanges, each with its ACK."""
        return usb_wire.answers(self.port.asks([request], tap))


class ThePortOnTheWire(WithAPort, unittest.TestCase):
    """The vectors of the oracle against the port: the same writes, the same bytes."""

    def test_every_case_of_the_oracle_is_answered_as_the_oracle_did(self) -> None:
        same = 0
        for case in vectors()["cases"]:
            with self.subTest(case=case["name"]):
                writes = [usb_wire.bytes_of(data) for data in case["writes"]]
                tap = next((exchange.get("tap") for exchange in case["exchanges"] if exchange.get("tap")), None)
                got = usb_wire.exchanges_of(self.port.asks(writes, tap))
                marks = usb_wire.verdicts(case, got)
                same += max(marks, key=usb_wire.WORST.get) == "same"
                self.assertNotIn(
                    "new", marks,
                    f"{case['name']}: the port wrote {[e['reply'] for e in got]!r}, "
                    f"the oracle {[e['reply'] for e in case['exchanges']]!r}",
                )
        self.assertEqual(same, len(vectors()["cases"]) - self.held(), "every other case is "
                                                                       "the same bytes")

    @staticmethod
    def held() -> int:
        """The cases whose difference is held with its reason: an issue of the port, or the
        word of the recorded stand-in."""
        return sum(bool(case.get("issue") or case.get("stand_in")) for case in vectors()["cases"])

    def test_a_held_difference_still_differs(self) -> None:
        """The day the port writes the oracle's bytes for a case whose difference is held in
        the vectors, the entry is stale: this says so."""
        stale = []
        for case in vectors()["cases"]:
            if not any("the_port" in exchange for exchange in case["exchanges"]):
                continue
            writes = [usb_wire.bytes_of(data) for data in case["writes"]]
            got = usb_wire.exchanges_of(self.port.asks(writes))
            if all(mine["reply"] == exchange["reply"] for mine, exchange in zip(case["exchanges"], got)):
                stale.append(case["name"])
        self.assertEqual(stale, [], "the port answers as the oracle does now: drop `the_port` and "
                                    "`issue` of these cases in wire_vectors.json")

    def test_the_vectors_are_the_oracles(self) -> None:
        names = [case["name"] for case in vectors()["cases"]]
        self.assertEqual(len(names), len(set(names)))
        self.assertEqual(len(names), 32)
        self.assertEqual(vectors()["oracle"]["application"]["commit"][:7], "fa39eb7")

    def test_a_difference_is_held_by_an_issue_or_said_as_the_stand_ins(self) -> None:
        """No text but an issue's number speaks for a difference of the port; a difference of
        the recorded stand-in says so by its own word (`replay --stand-in`)."""
        for case in vectors()["cases"]:
            with self.subTest(case=case["name"]):
                self.assertTrue(not case.get("issue") or usb_wire.is_an_issue(case["issue"]),
                                f"{case.get('issue')!r} is not an issue's number")
                self.assertTrue(not case.get("stand_in") or isinstance(case["stand_in"], str) and case["stand_in"],
                                "a stand-in is said in words")
                self.assertTrue(not (case.get("issue") and case.get("stand_in")), "one of the two")
                held = any("the_port" in exchange for exchange in case["exchanges"])
                self.assertEqual(held, bool(case.get("issue") or case.get("stand_in")),
                                 "the port's reply is held exactly for the cases with a reason")


def a_sign_waiting(port: usb_wire.Port, request: bytes, seconds: float = 1.5) -> socket.socket:
    """The request on a connection of its own. Nothing but the ACK may come in `seconds`:
    the wire confirms nothing by itself."""
    sock = socket.create_connection(port.address, timeout=5)
    sock.setblocking(False)
    sock.sendall(request)
    came = what_came(sock, seconds)
    if came != usb_wire.ACK:
        sock.close()
        raise AssertionError(f"the device wrote {came[:200]!r} before anyone tapped")
    return sock


def a_psbt_of_the_device(core: journey.Core) -> bytes:
    """A transaction of the device's account, as the journeys make one."""
    return (journey.a_transaction_of_the_device(core) or "").encode("ascii")


class WithTheRealKey(WithAPort):
    """The port with the real wallet behind the model's `Crypto` seam: what it says of its key
    is its own, so a test that the key stays means something. No node of Core."""

    real = True


class WithTheRealWallet(WithTheRealKey):
    """The port with the real wallet, and a node of Core to judge what it signs."""

    @classmethod
    def setUpClass(cls) -> None:
        if any(shutil.which(tool) is None for tool in ("bitcoind", "bitcoin-cli")):
            raise unittest.SkipTest("the device signs for real and Core judges it: bitcoind and "
                                    "bitcoin-cli are not on the PATH")
        super().setUpClass()
        cls.core = journey.Core(shutil.which("bitcoind"))
        cls.addClassCleanup(cls.core.stop)


class TheWireCannotConfirm(WithTheRealWallet, unittest.TestCase):
    """Production communication does not bypass the user: the wire has no confirm label.

    A connection is closed by the test that opened it, whatever comes: the port serves one
    connection at a time, and one left open would hold every test after it."""

    def test_a_sign_waits_for_a_tap_and_is_refused_on_cancel(self) -> None:
        sock = a_sign_waiting(self.port, b"sign " + a_psbt_of_the_device(self.core) + b"\r\n")
        self.addCleanup(sock.close)
        shown = self.port.console_says()
        templates = [event.get("template") for event in shown if event.get("event") == "screen"]
        self.assertIn("transaction", templates, shown)
        self.assertNotIn("alert", templates, "nothing was signed before the user tapped")
        self.port.tap("Cancel")
        self.assertEqual(what_came(sock, 10), b"error: User cancelled\r\n")

    def test_a_sign_is_answered_with_the_psbt_once_confirmed(self) -> None:
        sock = a_sign_waiting(self.port, b"sign " + a_psbt_of_the_device(self.core) + b"\r\n")
        self.addCleanup(sock.close)
        self.port.console_says()
        for _ in range(8):
            self.port.device.command(json.dumps({"cmd": "click", "text": "Confirm"}))
            came = what_came(sock, 1.5)
            if came:
                self.assertTrue(came.startswith(b"cHNi"), came[:80])
                self.assertTrue(came.endswith(b"\r\n"), came[-20:])
                judged = usb_wire.judge(self.core, came[:-2])
                self.assertTrue(judged.get("complete"), judged)
                self.assertTrue(judged.get("signatures"), judged)
                return
        self.fail("eight taps of Confirm, and the request is still waiting")

    def test_a_line_that_carries_a_confirm_label_confirms_nothing(self) -> None:
        psbt = a_psbt_of_the_device(self.core).decode("ascii")
        # the console line of the harness, sign and its label, sent as a command of the wire
        line = json.dumps({"cmd": "host", "request": "sign " + psbt, "confirm": "Confirm"})
        answer = self.asks(line.encode("ascii") + b"\r\n")
        self.assertEqual(len(answer), 1, answer)
        self.assertTrue(answer[0].startswith(ACK + "error: Can't find matching app"), answer[0][:120])
        self.assertLess(len(answer[0]), 200, "no PSBT came back: only the line of the error")
        # and the device waits for nobody
        self.assertEqual(self.asks(b"fingerprint\r\n"), [f"{ACK}{FINGERPRINT}\r\n"])


class TheConsoleIsNotOnTheWire(WithTheRealKey, unittest.TestCase):
    """The wire has the commands of the legacy's table and nothing of the console."""

    LINES = [
        b"!fb\r\n", b"!identity\r\n", b"!wipe\r\n", b"!reset\r\n", b"quit\r\n",
        b'{"cmd":"wipe"}\r\n',
        b'{"cmd":"host","request":"fingerprint"}\r\n',
        b'{"cmd":"host","request":"fingerprint","confirm":"Confirm"}\r\n',
        b'{"cmd":"mnemonic","value":"' + OTHER_WORDS.encode() + b'"}\r\n',
        b'{"cmd":"click","text":"Lock device"}\r\n',
        b"set network main\r\n",
    ]

    def test_every_line_of_the_console_is_a_request_no_app_knows(self) -> None:
        before = self.asks(b"fingerprint\r\n")
        self.assertEqual(before, [f"{ACK}{FINGERPRINT}\r\n"])
        for line in self.LINES:
            with self.subTest(line=line[:48]):
                answer = self.asks(line)
                self.assertEqual(len(answer), 1, answer)
                self.assertTrue(answer[0].startswith(ACK + "error: "), answer[0][:120])
                self.assertEqual(self.asks(b"fingerprint\r\n"), before, "the device is as it was")

    def test_set_mnemonic_from_a_host_is_refused_and_the_key_stays(self) -> None:
        before = self.asks(b"fingerprint\r\n")
        self.assertEqual(before, [f"{ACK}{FINGERPRINT}\r\n"])
        answer = self.asks(b"set_mnemonic " + OTHER_WORDS.encode() + b"\r\n")
        self.assertEqual(len(answer), 1, answer)
        self.assertTrue(answer[0].startswith(ACK + "error: Can't find matching app for this request:"), answer[0])
        self.assertEqual(self.asks(b"fingerprint\r\n"), before, "the words did not become the key")


class AClosedDevice(WithAPort, unittest.TestCase):
    """What a host gets from a device that is not unlocked: what the model answers since #147,
    in the legacy's framing. The policy is the owner's (#149): the bytes are pinned, not chosen."""

    to_the_menu = False
    LOCKED = f"{ACK}error: Device is locked\r\n"

    def test_a_fresh_device_refuses_before_its_pin(self) -> None:
        self.assertEqual(self.asks(b"fingerprint\r\n"), [self.LOCKED])
        self.assertEqual(self.asks(b"xpub m/84h/1h/0h\r\n"), [self.LOCKED])
        self.assertEqual(self.asks(b"setlabel Name\r\n"), [self.LOCKED], "no screen opens for it")
        self.assertEqual(self.asks(b"\r\n"), [f"{ACK}\r\n"], "the empty command is framing, not a request")

    def test_a_locked_device_refuses_as_a_fresh_one_does(self) -> None:
        self.port.to_the_menu()
        self.assertEqual(self.asks(b"fingerprint\r\n"), [f"{ACK}{FINGERPRINT}\r\n"])
        self.port.device.command(json.dumps({"cmd": "click", "text": "Lock device"}))
        self.assertEqual(self.asks(b"fingerprint\r\n"), [self.LOCKED])


def the_example_psbt() -> bytes:
    """The example `sign` request of the spec, without its word: what a code holds."""
    flows = json.loads((ROOT / "spec" / "flows" / "host.json").read_text(encoding="utf-8"))
    example = next(command["example"] for command in flows["commands"] if command["id"] == "sign")
    said = "sign "
    assert example["request"].startswith(said), example["request"][:40]
    return example["request"][len(said):].encode("ascii")


class OneRequestAtATime(WithAPort, unittest.TestCase):
    """One request at a time on the device, whichever host brought it (#533, `DIV.one-request-at-a-time`)."""

    scanner = True

    def test_the_wire_is_answered_busy_while_the_console_holds_a_request(self) -> None:
        self.port.device.ask(json.dumps({"cmd": "host", "request": "setlabel Busy"}))
        self.assertEqual(self.asks(b"getlabel\r\n"), [f"{ACK}error: Device is busy\r\n"])
        events, _ = self.port.device.ask(json.dumps({"cmd": "click", "text": "Cancel"}))
        refused = [event for event in events if event.get("event") == "host"]
        self.assertEqual([event["result"] for event in refused], ["error: User cancelled"])
        self.assertEqual(self.asks(b"getlabel\r\n"), [f"{ACK}Specter-DIY\r\n"], "the wire is free again")

    def test_the_wire_is_answered_busy_while_the_camera_holds_a_request(self) -> None:
        """The request of the camera waits (a PSBT read whole from the main menu) and the console
        holds nothing: a request on the wire is not begun all the same, and the camera's goes on.
        Before #533 the request of the wire took the place of the camera's, which was lost."""
        self.port.device.ask(json.dumps({"cmd": "click", "text": "Scan QR code"}))
        with socket.create_connection(self.scanner_address, timeout=10) as code:
            code.sendall(the_example_psbt() + b"\n")
            time.sleep(0.5)  # the code reaches the device through its scanner
        screen = self.port.device.command('{"cmd":"screen"}')
        self.assertEqual(screen["template"], "transaction", "the request of the camera waits")
        self.assertEqual(self.asks(b"getlabel\r\n"), [f"{ACK}error: Device is busy\r\n"])
        events, _ = self.port.device.ask(json.dumps({"cmd": "click", "text": "Confirm"}))
        shown = [event["template"] for event in events if event.get("event") == "screen"]
        self.assertEqual(shown[:1], ["qr_alert"], "the camera has its answer: the code of what was signed")
        self.port.device.ask(json.dumps({"cmd": "click", "text": "Close"}))
        self.assertEqual(self.asks(b"getlabel\r\n"), [f"{ACK}Specter-DIY\r\n"], "the wire is free again")


def limit_of_the_port() -> int:
    """The most one command may hold on the port, read from where the loopback names it
    (`LIMIT` in examples/loopback/usb.rs): a choice of the port, with its reason there."""
    source = (EXAMPLE.parent / "loopback" / "usb.rs").read_text()
    match = re.search(r"pub const LIMIT: usize = ([0-9 *]+);", source)
    assert match, "the loopback names its LIMIT"
    value = 1
    for factor in match.group(1).split("*"):
        value *= int(factor)
    return value


class TheLimitOfThePort(WithAPort, unittest.TestCase):
    """A command may hold at most `LIMIT` bytes on the port: the port's choice, not the
    legacy's (it writes the command to a file on its card and has no limit of its own). A host
    that sends bytes with no end is answered in the form of the legacy's errors, the memory of
    the device does not follow what the host sends, and the wire works again after the end of
    that command. (The host was rebooted on 2026-12-10 after a test binary of another lane grew
    to 19.9 GB: a server any process can talk to is bounded.)"""

    FLOOD = 64 * 1024 * 1024
    # What the device may grow while it is flooded: the limit, twice over for the doubling of
    # the buffer that holds the command, and twice over again for the allocator's own slack.
    SLACK = 8

    def resident_kib(self) -> int:
        """The bytes resident of the loopback, as the kernel counts them."""
        pid = self.port.port.child.pid
        with open(f"/proc/{pid}/status", encoding="ascii") as status:
            for line in status:
                if line.startswith("VmRSS:"):
                    return int(line.split()[1])
        self.fail(f"no VmRSS in the status of the loopback ({pid})")

    def read_lines(self, sock: socket.socket, lines: int, seconds: float = 20.0) -> bytes:
        sock.settimeout(seconds)
        came = b""
        while came.count(b"\r\n") < lines:
            data = sock.recv(65536)
            if not data:
                break
            came += data
        return came

    def test_a_host_that_sends_64_mib_with_no_end_is_answered_and_the_device_stays_flat(self) -> None:
        limit = limit_of_the_port()
        self.assertGreater(limit, 136_192, "room for the PSBT of 300 inputs the note measures")
        self.assertGreater(self.FLOOD, 32 * limit, "the flood is far past the limit")
        bound_kib = limit * self.SLACK // 1024
        before = self.resident_kib()
        sock = socket.create_connection(self.port.address, timeout=120)
        try:
            chunk = b"x" * 65536
            began = time.monotonic()
            for _ in range(self.FLOOD // len(chunk)):
                sock.sendall(chunk)
            took = time.monotonic() - began
            time.sleep(0.5)  # what the kernel still holds of the flood is read and dropped
            after = self.resident_kib()
            # first what is measured, so that a port without the limit fails on its memory and
            # not on a wait for an answer that never comes
            self.assertLessEqual(
                after - before, bound_kib,
                f"the device holds {after - before} KiB more after {self.FLOOD >> 20} MiB sent with no end "
                f"in {took:.1f} s (resident {before} to {after} KiB): the limit of {limit} bytes is not kept",
            )
            self.assertEqual(self.read_lines(sock, 2), b"ACK\r\nerror: command too long\r\n")
            # the end of that command starts the wire again, and the next command is taken
            # whole even where it comes in two reads (a pause between them keeps them two)
            sock.sendall(b"\r\n")
            time.sleep(0.3)
            sock.sendall(b"getla")
            time.sleep(0.3)
            sock.sendall(b"bel\r\n")
            self.assertEqual(self.read_lines(sock, 2), b"ACK\r\nSpecter-DIY\r\n")
        finally:
            sock.close()


class TheLegacyClientOverASerialPort(WithAPort, unittest.TestCase):

    def test_the_legacy_serial_client_speaks_to_the_port_through_a_pty(self) -> None:
        socat = shutil.which("socat")
        if socat is None:
            raise unittest.SkipTest("socat is not on the PATH (apt install socat)")
        tree = legacy_root()
        if tree is None:
            raise unittest.SkipTest("the oracle tree is not here: name it in SPECTER_LEGACY_ROOT "
                                    "(hwidevice.py is the legacy's own client)")
        try:
            import serial  # noqa: F401  (pyserial: requirements.txt)

            importlib.import_module("hwilib")
        except ImportError as error:
            raise unittest.SkipTest(f"pyserial and hwilib are needed (uv pip install hwi): {error}") from None
        spec = importlib.util.spec_from_file_location("hwidevice", tree / "hwidevice.py")
        assert spec is not None and spec.loader is not None
        hwidevice = importlib.util.module_from_spec(spec)
        with warnings.catch_warnings():
            # hwi 3.2.0 imports with a DeprecationWarning on Python 3.12: the package's, not ours
            warnings.simplefilter("ignore", DeprecationWarning)
            spec.loader.exec_module(hwidevice)
        host, port = self.port.address
        with tempfile.TemporaryDirectory(prefix="specte-usb-") as tmp:
            link = os.path.join(tmp, "specter-usb")
            # the README of the board's tools: a pseudo-terminal bridged to the port of the loopback
            bridge = subprocess.Popen(
                [socat, "-d", "-d", f"pty,raw,echo=0,link={link}", f"tcp:{host}:{port}"],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                start_new_session=True)
            try:
                deadline = time.monotonic() + 10
                while not os.path.exists(link) and time.monotonic() < deadline:
                    time.sleep(0.05)
                self.assertTrue(os.path.exists(link), "socat made no pseudo-terminal")
                device = hwidevice.SpecterUSBDevice(link)
                self.assertEqual(device.query("getlabel", 5), "Specter-DIY")
                self.assertEqual(device.query("fingerprint", 5), FINGERPRINT)
                unknown = device.query("hello there", 5)
                self.assertTrue(unknown.startswith("error: Can't find matching app for this request:"), unknown)
                self.assertEqual(device.query("", 5), "", "an empty command answers an empty line")
            finally:
                bridge.terminate()
                try:
                    bridge.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    bridge.kill()
                    bridge.wait()


if __name__ == "__main__":
    unittest.main(verbosity=2)
