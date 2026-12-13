#!/usr/bin/env python3
"""Independent tests for `usb_sign.py`: the framing of what goes and comes on the wire of
Specter-DIY as seen from the wallet, the reading of the answer, and the journey `usb-sign`
against a device of no port and a wire of no device.

    PYTHONDONTWRITEBYTECODE=1 .venv/bin/python rust/board/tools/test_usb_sign.py

Nothing here calls Rust code from the port: the side of the device on the wire is a socket
of the test (`FakePort`) that speaks the framing of the legacy, and the console is a few
lines kept in a queue (`FakeConsole`). The journey for real is
`journey.py --loopback --real --journey usb-sign`, judged by Core.
"""

from __future__ import annotations

import argparse
import base64
import json
import socket
import sys
import tempfile
import threading
import time
import unittest
from collections import deque
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import journey  # noqa: E402
import usb_sign  # noqa: E402
import usb_wire  # noqa: E402

FINGERPRINT = journey.TEST_FINGERPRINT
ACK = usb_wire.ACK
END = usb_sign.END
REFUSAL = b"error: User cancelled"
SIGNED = usb_sign.PSBT_MAGIC + bytes.fromhex("020102030405060708090a0b0c0d0e0f10")
UNSIGNED = usb_sign.PSBT_MAGIC + b"unsigned bytes of the test"
SIGNED_B64 = base64.b64encode(SIGNED).decode("ascii")
MENU = {"event": "screen", "screen": "Menu", "template": "menu", "title": "What do you want to do?",
        "message": "", "note": "", "popup": False, "labels": [],
        "buttons": [{"text": t, "value": None} for t in ("Scan QR code", "Lock device")]}
REVIEW = {"event": "screen", "screen": "TransactionScreen", "template": "transaction",
          "title": 'Inputs:\n0.50000000 tBTC\nfrom "Default"', "message": "", "note": "", "popup": True,
          "labels": [], "buttons": [{"text": "Cancel", "value": None}, {"text": "Confirm", "value": None}]}


class FakePort:
    """The side of the device on the wire: one connection at a time, the framing of the
    legacy. A `sign` waits for a tap (`taps`) unless `eager`; answers as `answer`, cut in
    `pieces` or held open (`hold`), or not at all (`no_ack`)."""

    def __init__(self, answer: bytes = SIGNED_B64.encode() + END, *, pieces=None, hold=False, eager=False,
                 no_ack=False, on_tap=None):
        self.answer = answer
        self.pieces = pieces
        self.hold = hold
        self.eager = eager
        self.no_ack = no_ack
        self.on_tap = on_tap  # told when a sign waits for the user
        self.asked: list[bytes] = []
        self.taps: deque[str] = deque()  # a tap for the request waiting
        self.got: list[str] = []  # the taps the wire had, in order
        self.waiting = threading.Event()
        self.listener = socket.socket()
        self.listener.bind(("127.0.0.1", 0))
        self.listener.listen(8)
        self.address = self.listener.getsockname()
        self.thread = threading.Thread(target=self.serve, daemon=True)
        self.thread.start()

    def serve(self) -> None:
        while True:
            try:
                conn, _ = self.listener.accept()
            except OSError:
                return
            with conn:
                try:
                    self.one(conn)
                except OSError:
                    pass

    def one(self, conn: socket.socket) -> None:
        conn.settimeout(10)
        came = b""
        while len(came) < 5 or not came.endswith(END):  # the start-over, a command, its end
            came += conn.recv(65536)
        assert came.startswith(usb_sign.START_OVER), came
        command = came[len(usb_sign.START_OVER):-len(END)]
        self.asked.append(command)
        if not self.no_ack:
            conn.sendall(ACK)
        if command == b"fingerprint":
            conn.sendall(FINGERPRINT.encode() + END)
        elif command.startswith(b"sign "):
            answer = self.answer
            if self.eager:  # the acknowledgement first, as the legacy writes it; the answer unasked
                conn.sendall(answer)
            else:
                self.waiting.set()
                if self.on_tap is not None:
                    self.on_tap()
                while not self.taps:
                    time.sleep(0.005)
                if self.taps.popleft() == "Cancel":
                    answer = REFUSAL + END
                if self.pieces is not None:
                    for piece in self.pieces:
                        conn.sendall(piece)
                        time.sleep(0.02)
                elif self.hold:
                    conn.sendall(answer[:-len(END)])  # no end of a line, and the connection stays
                    time.sleep(5)
                else:
                    conn.sendall(answer)

    def tap(self, text: str) -> None:
        self.taps.append(text)
        self.got.append(text)

    def close(self) -> None:
        self.listener.close()


class FakeConsole:
    """The console of the fake device: what it has to say, a line at a time, then silence."""

    def __init__(self):
        self.lines: deque[bytes] = deque()
        self.quiet_seconds = 1.0

    def tell(self, event: dict) -> None:
        self.lines.append(json.dumps(event).encode("utf-8"))

    def readline(self) -> bytes | None:
        if self.lines:
            return self.lines.popleft()
        time.sleep(0.01)
        return None

    def send(self, line: str) -> None:
        pass

    def close(self) -> None:
        pass


def a_fake(out: Path, port: FakePort, *, console_answer: str = SIGNED_B64):
    """A device of no port whose wire is `port`: the review opens for a request of the console
    and for one of the wire; a tap goes to the wire while it waits for the user."""

    class FakeDevice:
        def __init__(self):
            self.out = out
            self.port = FakeConsole()
            self.pictures = 0
            self.seq = 0
            self.state = "menu"
            self.screen: dict = dict(MENU)
            self.said: list[str] = []

        def say(self, text: str) -> None:
            self.said.append(text)

        def _screen(self, screen: dict) -> dict:
            self.seq += 1
            self.screen = {**screen, "seq": self.seq}
            return self.screen

        def ask(self, line: str, timeout: float = 60.0):
            cmd = json.loads(line)
            kind = cmd["cmd"]
            ack = {"event": "ack", "cmd": kind, "ok": True}
            if kind == "host":
                self.state = "console"
                self.port.tell(self._screen(REVIEW))  # told on the console, as the device does
                return [], ack
            if kind == "click":
                text = cmd["text"]
                if text == "Cancel":
                    if self.state == "wire":
                        port.tap("Cancel")
                    menu = self._screen(MENU)
                    return [menu], ack
                if text == "Confirm":
                    if self.state == "wire":
                        port.tap("Confirm")
                        return [self._screen(MENU)], ack
                    menu = self._screen(MENU)
                    return [menu, {"event": "host", "seq": self.seq, "result": console_answer}], ack
            raise AssertionError(f"unexpected line {line[:60]}")

        def command(self, line: str, timeout: float = 60.0) -> dict:
            sent = json.loads(line)
            if sent.get("cmd") == "click":
                self.on_screen(sent["text"])
            events, ack = self.ask(line, timeout)
            assert ack["ok"]
            return [event for event in events if event.get("event") == "screen"][-1]

        def on_screen(self, text: str | None) -> None:
            shown = [button["text"] for button in self.screen.get("buttons") or []]
            assert not shown or text in shown, (text, self.screen)

        def picture(self, name: str) -> Path:
            from PIL import Image

            self.pictures += 1
            path = out / f"{self.pictures:02d}-{name}.png"
            Image.new("RGB", (48, 80), (0, 0, 0)).save(path)
            return path

    device = FakeDevice()

    def asked_on_the_wire() -> None:
        """The console tells of what the wire asked: the review, then the acknowledgement."""
        device.state = "wire"
        review = device._screen(REVIEW)
        device.port.tell(review)
        device.port.tell({"event": "ack", "cmd": "host", "ok": True})

    port.on_tap = asked_on_the_wire
    return device


class FakeCore:
    """What the journey asks of Core; `judge` counts what it is asked to judge."""

    def __init__(self):
        self.height = 101
        self.judged: list[str] = []
        self.wallet = "device1"

    def fund(self, fingerprint, xpub, path=None, wallet=None):
        return {"wallet": "device1", "address": "bcrt1qfake", "btc": "0.50000000"}

    def psbt(self):
        return base64.b64encode(UNSIGNED).decode("ascii")

    def ask(self, *args, wallet=None):
        if args[0] == "decodepsbt":
            return {"tx": {"txid": "aa" * 32}, "fee": 0.00000141,
                    "inputs": [{"witness_utxo": {"amount": 0.5}}],
                    "outputs": []}
        if args[0] == "gettransaction":
            return {"blockhash": "00" * 32, "confirmations": 1}
        if args[0] == "getblockheader":
            return {"height": self.height}
        raise AssertionError(f"unexpected ask {args[:1]}")

    def judge(self, signed):
        self.judged.append(signed)
        assert base64.b64decode(signed) == SIGNED
        self.height += 1
        return {"complete": True, "mempool": True, "txid": "bb" * 32, "confirmations": 1}


class TheFraming(unittest.TestCase):
    """What goes and comes, byte for byte, from the side of the wallet."""

    def test_the_request_is_the_form_of_the_client_of_the_legacy(self) -> None:
        command = b"sign " + b"cHNi" * 40
        writes = usb_sign.writes_of(command)
        self.assertEqual(b"".join(writes), b"\r\n\r\n" + command + b"\r\n", "hwidevice.py: EOL * 2, the command, EOL")
        self.assertTrue(all(len(data) == usb_sign.READ for data in writes[:-1]), "reads of 64 bytes")
        self.assertLessEqual(len(writes[-1]), usb_sign.READ)
        self.assertEqual(usb_sign.writes_of(b"fingerprint"), [b"\r\n\r\nfingerprint\r\n"])

    def test_the_answer_is_read_from_the_ack_to_its_end_of_a_line(self) -> None:
        self.assertEqual(usb_sign.the_answer(b"cHNi\r\n"), b"cHNi")
        self.assertEqual(usb_sign.the_answer(b"\r\n"), b"", "the empty answer")
        self.assertEqual(usb_sign.the_answer(REFUSAL + END), REFUSAL)

    def test_nothing_without_its_end_is_an_answer(self) -> None:
        for cut in (b"cHNi", b"cHNi\r", b"error: User cancel"):
            with self.subTest(cut=cut):
                with self.assertRaisesRegex(usb_sign.UsbSignError, "without its end"):
                    usb_sign.the_answer(cut)

    def test_what_follows_the_end_is_not_the_answer_s(self) -> None:
        with self.assertRaisesRegex(usb_sign.UsbSignError, "more after the answer"):
            usb_sign.the_answer(b"cHNi\r\nmore\r\n")

    def test_a_command_that_needs_no_user_is_answered_at_once(self) -> None:
        port = FakePort()
        self.addCleanup(port.close)
        found = usb_sign.Wire(port.address).ask(b"fingerprint")
        self.assertEqual((found["answer"], found["writes"]), (FINGERPRINT, 1))
        self.assertEqual(port.asked, [b"fingerprint"])

    def test_the_ack_is_read_before_anyone_taps_and_nothing_comes_before(self) -> None:
        port = FakePort()
        self.addCleanup(port.close)
        with usb_sign.Wire(port.address, still=0.05).open(b"sign cHNi") as waiting:
            self.assertEqual(waiting.ack_after_ms >= 0, True)
            self.assertEqual(waiting.before_the_user, b"", "the wire confirms nothing by itself")
            self.assertFalse(waiting.came_whole(0.02))
            port.tap("Confirm")
            answered = waiting.answer(5)
        self.assertEqual(base64.b64decode(answered["answer"]), SIGNED)

    def test_a_device_that_answers_before_the_tap_is_seen(self) -> None:
        port = FakePort(eager=True)
        self.addCleanup(port.close)
        with usb_sign.Wire(port.address, still=0.05).open(b"sign cHNi") as waiting:
            self.assertNotEqual(waiting.before_the_user, b"", "the answer came before anyone tapped")
        self.assertEqual(port.got, [])

    def test_a_truncated_answer_is_not_taken_for_one(self) -> None:
        port = FakePort(pieces=[ACK[:4], SIGNED_B64.encode()[:50]])
        self.addCleanup(port.close)
        with usb_sign.Wire(port.address, still=0.02).open(b"sign cHNi") as waiting:
            port.tap("Confirm")
            with self.assertRaisesRegex(usb_sign.UsbSignError, "without the end"):
                waiting.answer(5)

    def test_an_answer_that_never_ends_is_not_taken_for_one(self) -> None:
        port = FakePort(hold=True)
        self.addCleanup(port.close)
        with usb_sign.Wire(port.address, still=0.02).open(b"sign cHNi") as waiting:
            port.tap("Confirm")
            with self.assertRaisesRegex(usb_sign.UsbSignError, "without its end"):
                waiting.answer(0.3)

    def test_no_ack_is_no_answer(self) -> None:
        port = FakePort(no_ack=True)
        self.addCleanup(port.close)
        with self.assertRaisesRegex(usb_sign.UsbSignError, "no ACK"):
            usb_sign.Wire(port.address, ack_timeout=0.2).open(b"fingerprint")

    def test_where_nothing_listens_the_wire_says_so(self) -> None:
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            gone = probe.getsockname()
        with self.assertRaisesRegex(usb_sign.UsbSignError, "nothing listens"):
            usb_sign.Wire(gone).ask(b"fingerprint")

    def test_the_refusal_is_not_a_signed_transaction(self) -> None:
        with self.assertRaisesRegex(usb_sign.UsbSignError, "refused on the wire"):
            usb_sign.psbt_of(REFUSAL)
        for not_a_psbt in (base64.b64encode(b"hello there"), b"cHNi!!", b""):
            with self.subTest(not_a_psbt=not_a_psbt):
                with self.assertRaises(usb_sign.UsbSignError):
                    usb_sign.psbt_of(not_a_psbt)
        self.assertEqual(usb_sign.psbt_of(SIGNED_B64.encode()), SIGNED)


class TheJourney(unittest.TestCase):
    """`run_journey` end to end against a device of no port and a wire of no device."""

    def run_it(self, out: Path, port: FakePort, **how) -> tuple[dict, object, object]:
        device = a_fake(out, port)
        core = FakeCore()
        record = usb_sign.run_journey(device, core, out, port.address, FINGERPRINT, "tpubtest",
                                      ocr=False, still=0.02, tap_wait=0.02, **how)
        return record, device, core

    def test_the_journey_end_to_end(self) -> None:
        port = FakePort()
        self.addCleanup(port.close)
        with tempfile.TemporaryDirectory(prefix="specte-usb-sign-") as td:
            out = Path(td)
            record, device, core = self.run_it(out, port)
            self.assertTrue(record["ok"], f"{record.get('error')} {record['checks']}")
            self.assertFalse(any(not ok for ok in record["checks"].values()))
            self.assertEqual(record["checks"]["the_same_bytes_as_over_the_console"], True)
            self.assertEqual(record["signed_psbt_sha256"], record["signed_over_the_console_sha256"])
            self.assertEqual(port.asked, [b"fingerprint"] + [b"sign " + base64.b64encode(UNSIGNED)] * 2)
            self.assertEqual(port.got, ["Cancel", "Confirm"], "refused once, confirmed once")
            self.assertEqual(record["taps"], 1)
            self.assertEqual(core.judged, [SIGNED_B64])
            files = out / "usb-sign"
            self.assertEqual((files / "signed-from-the-wire.psbt").read_bytes(), SIGNED)
            self.assertEqual((files / "signed-from-console.psbt").read_bytes(), SIGNED)
            self.assertEqual((files / "refused.txt").read_text(), "error: User cancelled\n")
            self.assertIn("error: User cancelled", (files / "wire.log").read_text())
            # the frames of the wire are named as the wire's, beside the picture of the device
            self.assertEqual(record["the_review"]["picture"], "02-usb-sign-review.png")
            self.assertEqual(record["the_request"]["picture"], "02-wire-request.png")
            self.assertEqual(record["the_refusal"]["picture"], "01-usb-sign-refused.png")
            self.assertEqual(record["the_refusal"]["the_wire"]["picture"], "01-wire-refusal.png")
            self.assertEqual(record["the_answer"]["picture"], "02-wire-answer.png")
            for named in ("the_request", "the_answer"):
                self.assertTrue((out / record[named]["picture"]).is_file(), named)
            self.assertTrue((out / record["the_refusal"]["the_wire"]["picture"]).is_file())

    def test_a_truncated_answer_ends_the_journey_and_core_judges_nothing(self) -> None:
        port = FakePort(pieces=[SIGNED_B64.encode()[:60]])
        self.addCleanup(port.close)
        with tempfile.TemporaryDirectory(prefix="specte-usb-sign-") as td:
            out = Path(td)
            record, _, core = self.run_it(out, port)
            names = [p.name for p in (out / "usb-sign").iterdir()]
        self.assertFalse(record["ok"])
        self.assertIn("without the end", record["error"])
        self.assertNotIn("signed-from-the-wire.psbt", names)
        self.assertNotIn("core_finalizes_it", record["checks"])
        self.assertEqual(core.judged, [])

    def test_a_wire_that_answers_before_the_tap_fails_the_journey(self) -> None:
        port = FakePort(eager=True)
        self.addCleanup(port.close)
        with tempfile.TemporaryDirectory(prefix="specte-usb-sign-") as td:
            record, _, _ = self.run_it(Path(td), port)
        self.assertFalse(record["ok"])
        self.assertEqual(record["checks"]["nothing_comes_on_the_wire_before_the_user_taps"], False)
        self.assertIn("before anyone tapped", record["error"])
        self.assertNotIn("core_finalizes_it", record["checks"], "nothing signed unasked is given to Core")

    def test_a_user_who_refuses_the_signature_gets_the_refusal_and_nothing_is_judged(self) -> None:
        port = FakePort(answer=REFUSAL + END)
        self.addCleanup(port.close)
        with tempfile.TemporaryDirectory(prefix="specte-usb-sign-") as td:
            out = Path(td)
            record, _, core = self.run_it(out, port)
            self.assertFalse((out / "usb-sign" / "signed-from-the-wire.psbt").exists())
        self.assertFalse(record["ok"])
        self.assertIn("refused on the wire", record["error"])
        self.assertNotIn("core_finalizes_it", record["checks"])
        self.assertEqual(core.judged, [])

    def test_without_core_or_a_wire_the_journey_says_why(self) -> None:
        without_core = usb_sign.run_journey(None, None, Path("."), ("127.0.0.1", 1), FINGERPRINT, "tpubtest")
        self.assertIn("needs it", without_core["error"])
        with tempfile.TemporaryDirectory(prefix="specte-usb-sign-") as td:
            bare = a_fake(Path(td), FakePort())  # a device whose console says no wire
            bare.port = FakeConsole()
            with self.assertRaisesRegex(journey.JourneyError, "wire on a port"):
                journey.journey_usb_sign(bare, object(), Path(td))


class JourneyRegistration(unittest.TestCase):
    """`usb-sign` is registered in `journey.py`, and only it gives the loopback its wire."""

    def test_usb_sign_in_probes_registry(self) -> None:
        self.assertIn("usb-sign", journey.PROBES)
        self.assertTrue(callable(journey.journey_usb_sign))

    def test_the_loopback_has_its_wire_for_this_journey_alone(self) -> None:
        with tempfile.TemporaryDirectory(prefix="specte-usb-sign-") as td:
            args = argparse.Namespace(real=True, card=False, probe="usb-sign", out=Path(td))
            more = journey.loopback_more(args)
            self.assertEqual(more[0], "--wallet=real")
            self.assertEqual(more[1][:16], f"{journey.USB_FLAG}=127.0.0.1:")
            host, port = usb_sign.address_of(more[1].split("=", 1)[1])
            self.assertEqual(usb_sign.address_of(f"{host}:{port}"), (host, port))
            with socket.socket() as probe:  # the port was taken free, and left free for the device
                probe.bind((host, port))
            for other in (argparse.Namespace(real=True, card=False, probe="qr-sign", out=Path(td)),
                          argparse.Namespace(real=False, card=True, probe=None, out=Path(td))):
                self.assertFalse(any(arg.startswith(journey.USB_FLAG) for arg in journey.loopback_more(other)),
                                 other.probe)

    def test_the_report_names_a_frame_of_the_wire_as_the_wire_s(self) -> None:
        import story_report

        with tempfile.TemporaryDirectory(prefix="specte-usb-sign-") as td:
            run = Path(td)
            for name, where in (("03-wire-request.png", story_report.WIRE), ("02-wire-refusal.png", story_report.WIRE),
                                ("02-wire-answer.png", story_report.WIRE),
                                ("03-usb-sign-review.png", story_report.DEVICE), ("01-confirmation.png", story_report.DEVICE),
                                ("03-wallet-text-code-01.png", story_report.WALLET)):
                with self.subTest(name=name):
                    self.assertEqual(story_report.origin_of(run / name), where)

    def test_a_frame_of_the_wire_is_drawn_and_its_long_lines_are_shown_by_their_head(self) -> None:
        with tempfile.TemporaryDirectory(prefix="specte-usb-sign-") as td:
            out = Path(td)
            drawn = usb_sign.draw_wire_frame("the wire", [(">", b"\r\n\r\nfingerprint\r\n"),
                                                           ("<", b"cHNi" * 60 + b"\r\n")], out / "04-wire-x.png")
            self.assertEqual(drawn.name, "04-wire-x.png")
            self.assertEqual(usb_sign.shown(b"cHNi" * 60 + b"\r\n"), "cHNi" * 10 + "... (242 bytes)")
            self.assertEqual(usb_sign.shown(b"ACK\r\n"), "ACK\r\n")

    def test_the_wire_is_read_from_the_command_the_loopback_runs_with(self) -> None:
        class RunWith:
            def __init__(self, *args):
                self.child = argparse.Namespace(args=["loopback", "regtest", *args])

        device = argparse.Namespace(port=RunWith("--wallet=real", "--usb=127.0.0.1:8790"))
        self.assertEqual(journey.wire_of(device), "127.0.0.1:8790")
        self.assertIsNone(journey.wire_of(argparse.Namespace(port=RunWith("--wallet=real"))))
        self.assertIsNone(journey.wire_of(argparse.Namespace(port=object())))


if __name__ == "__main__":
    unittest.main(verbosity=2)
