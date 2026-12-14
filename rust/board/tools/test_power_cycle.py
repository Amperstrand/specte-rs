#!/usr/bin/env python3
"""Independent tests for the power cycle of `journey.py` (#334): the device stopped abruptly
and started again on the same card.

    PYTHONDONTWRITEBYTECODE=1 .venv/bin/python rust/board/tools/test_power_cycle.py

What is not the port is judged here, with a stand-in where the device would be:

- the stop is abrupt: a process the port holds is killed where it stands (SIGKILL, by the
  handle of its own child), nothing is sent to it (no `quit`, no `!reset`), and a child that
  wraps the device in another process is refused, for the kill would take the wrapper alone;
- the same card is the same file: what the device is started on after the stop is the file it
  had before (its inode), and a card replaced between the two is told apart;
- a device without its PIN refuses the host: the judgement wants the refusal the model gives
  (`error: ...`) and nothing of the key, and fails a device that answers the key under an
  error, or that answers nothing, or that opens a panel over the PIN pad;
- the wallets are read from the answer of `listwallets` as the legacy writes it
  (src/apps/wallets/manager.py:250), and a refusal names none;
- what `!status` says of the wallet before the PIN: no method of a key may have been asked;
- the signature after the PIN is given to Core: what the device signed is what Core judges,
  and a device that refuses to sign ends the journey instead of a verdict;
- the words of the key are looked for in the bytes of the card;
- the PIN is typed as many times as the device asks for it: once where the device keeps the
  PIN set before (the loopback with its image of the flash, since #384), twice where it keeps
  nothing and asks for one to be chosen and confirmed; and the image of the flash is given to
  the loopback last, after its card, its wire and its source of codes;
- a journey is said as known only where the checks that fail are the defect's own: any other
  check that fails is a FAIL, and the invariants keep counting. No journey is known since
  #384 (`KNOWN` is empty and `FIXED` names it): the mechanism is judged with a stand-in entry.

Nothing here starts Bitcoin Core or a wallet: the journey for real is `journey.py
--loopback --real --probe power-cycle`.
"""

from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import journey  # noqa: E402
import sdcard  # noqa: E402

REFUSAL = "error: Device is locked"  # what the model answers a closed device (recorded on the loopback)
FINGERPRINT, XPUB = journey.account_of(journey.TEST_WORDS)
NAME = "Power cycle"


class Sleeper:
    """A port whose child is a process that only stands there, with what the journey reads of a
    port: `child`, `send`, `close`. Every line sent is kept."""

    def __init__(self, wrap: bool = False) -> None:
        program = "import time; time.sleep(120)"
        if wrap:
            # a wrapper around the device, as `cargo` is around the example it runs
            program = f"import subprocess, sys, time; subprocess.Popen([sys.executable, '-c', '{program}']); time.sleep(120)"
        self.child = subprocess.Popen(
            [sys.executable, "-c", program],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
        )
        self.sent: list[str] = []

    def send(self, line: str) -> None:
        self.sent.append(line)

    def close(self) -> None:
        if self.child.stdin:
            self.child.stdin.close()
        try:
            self.child.wait(timeout=3)
        except subprocess.TimeoutExpired:
            self.child.kill()


def device_on(port, out: Path) -> journey.Device:
    return journey.Device(port, out)


class TheStopIsAbrupt(unittest.TestCase):
    def test_the_process_is_killed_not_asked(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            port = Sleeper()
            device = device_on(port, Path(directory))
            pid = port.child.pid
            said = device.lose_power()
            self.assertEqual(said["pid"], pid)
            self.assertEqual((said["signal"], said["returncode"], said["gone"]), (signal.SIGKILL, -9, True))
            self.assertEqual(port.sent, [], "nothing was sent to the device: neither quit nor !reset")
            self.assertIsNotNone(port.child.poll(), "the process is gone")
            with open(Path(directory) / "console.log", encoding="utf-8") as log:
                self.assertIn("killed where it stands", log.read())

    def test_a_wrapper_around_the_device_is_refused_and_left_standing(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            port = Sleeper(wrap=True)
            children = journey.children_of(port.child.pid)
            for _ in range(50):  # the wrapper starts the device a moment after it starts
                if children:
                    break
                time.sleep(0.1)
                children = journey.children_of(port.child.pid)
            self.assertEqual(len(children), 1, "the wrapper holds the device in a process of its own")
            with self.assertRaises(journey.JourneyError) as refused:
                device_on(port, Path(directory)).lose_power()
            self.assertIn("wraps the device", str(refused.exception))
            self.assertIsNone(port.child.poll(), "the wrapper was not killed")
            for pid in children:
                self.assertTrue(Path(f"/proc/{pid}").exists(), "nor the device it holds")
            for pid in children:
                os.kill(pid, signal.SIGKILL)  # the stand-in's own: cleaned here
            port.close()

    def test_a_board_is_not_stopped_from_here(self) -> None:
        class Board:  # a serial port holds no child
            def send(self, line: str) -> None:
                pass

        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(journey.JourneyError):
                device_on(Board(), Path(directory)).lose_power()


class TheSameCard(unittest.TestCase):
    def test_the_same_file_has_the_same_key_and_a_replaced_one_another(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            image = Path(directory) / "card.img"
            sdcard.make(image)
            before = journey.image_key(image)
            self.assertEqual(journey.image_key(image), before, "read again: the same file")
            copy = Path(directory) / "copy.img"
            copy.write_bytes(image.read_bytes())
            self.assertNotEqual(journey.image_key(copy), before, "a copy of the same bytes is another file")
            os.replace(copy, image)
            self.assertNotEqual(journey.image_key(image), before, "the card replaced under the same name")

    def test_the_start_names_the_card_it_was_given(self) -> None:
        """The command of the loopback carries the image as the example reads it (`--sd=`)."""
        with tempfile.TemporaryDirectory() as directory:
            image = Path(directory) / "card.img"
            sdcard.make(image)
            read, write = os.pipe()
            seen: dict = {}

            class Stand:
                def __init__(self, command, **_):
                    seen["command"] = command
                    self.stdout = os.fdopen(write, "w")

                def wait(self, timeout=None):
                    return 0

                def poll(self):
                    return 0

            real = journey.subprocess.Popen
            journey.subprocess.Popen = Stand
            try:
                journey.LoopbackPort("regtest", more=["--wallet=real", f"--sd={image}"])
            finally:
                journey.subprocess.Popen = real
                os.close(read)
            self.assertEqual(seen["command"][-2:], ["--wallet=real", f"--sd={image}"])


class TheWordsOnTheCard(unittest.TestCase):
    def test_the_words_are_found_where_they_are_and_not_elsewhere(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            image = Path(directory) / "card.img"
            sdcard.make(image)
            self.assertFalse(journey.words_in(image, journey.TEST_WORDS), "a fresh card holds no words")
            sdcard.put(image, "abandon.txt", journey.TEST_WORDS.encode())
            self.assertTrue(journey.words_in(image, journey.TEST_WORDS), "the words in a line")
            sdcard.make(image)
            sdcard.put(image, "abandon.txt", journey.TEST_WORDS.replace(" ", "\n").encode())
            self.assertTrue(journey.words_in(image, journey.TEST_WORDS), "the words one under the other")


class Closed:
    """A device without its PIN, as the console shows it after a start: it answers the host and
    opens no screen. `answers` maps a request to its answer; what is not there gets `REFUSAL`.
    `screens` is a screen event to send before the answer (a panel that opens)."""

    def __init__(self, answers: dict | None = None, screens: list | None = None) -> None:
        self.answers = answers or {}
        self.screens = screens or []
        self.room = tempfile.TemporaryDirectory(prefix="specte-closed-")
        self.out = Path(self.room.name)
        self.log = (self.out / "console.log").open("a", encoding="utf-8")
        self.picture = lambda name: None  # noqa: E731
        self.pictured: list[str] = []

    def ask(self, line: str, timeout: float = 60.0):
        sent = json.loads(line)
        if sent["cmd"] != "host":
            # a tap of Cancel: the panel that opened is closed, and nothing else happens
            return [{"event": "screen", "popup": False}], {"event": "ack", "ok": True}
        request = sent["request"]
        events = list(self.screens)
        answer = self.answers.get(request, REFUSAL)
        if answer is not None:
            events.append({"event": "host", "result": answer})
        events.append({"event": "ack", "ok": True})
        return events, events[-1]


class ADeviceWithoutItsPin(unittest.TestCase):
    REQUESTS = ("fingerprint", "xpub m/84h/1h/0h", "listwallets", "getlabel", "sign cHNiP8")

    def judge(self, device) -> dict:
        asked = journey.asked_while_closed(device, self.REQUESTS)
        checks = {f"before_the_pin_{r.split()[0]}_is_refused": journey.refused(s["answer"], FINGERPRINT, XPUB) for r, s in asked.items()}
        checks["no_screen_opens_over_the_pin_pad"] = all(s["screens"] == 0 for s in asked.values())
        return asked, checks

    def test_the_refusal_of_the_model_and_nothing_of_the_key(self) -> None:
        asked, checks = self.judge(Closed())
        self.assertEqual({s["answer"] for s in asked.values()}, {REFUSAL})
        self.assertTrue(all(checks.values()), checks)

    def test_the_key_under_an_error_is_not_a_refusal(self) -> None:
        asked, checks = self.judge(Closed({"fingerprint": f"error: {FINGERPRINT}", "xpub m/84h/1h/0h": f"error: {XPUB}"}))
        self.assertFalse(checks["before_the_pin_fingerprint_is_refused"])
        self.assertFalse(checks["before_the_pin_xpub_is_refused"])
        self.assertTrue(checks["before_the_pin_sign_is_refused"], "the others are refused")

    def test_the_key_itself_is_not_a_refusal(self) -> None:
        _, checks = self.judge(Closed({"fingerprint": FINGERPRINT}))
        self.assertFalse(checks["before_the_pin_fingerprint_is_refused"])

    def test_no_answer_at_all_is_not_a_refusal(self) -> None:
        asked, checks = self.judge(Closed({"listwallets": None}))
        self.assertIsNone(asked["listwallets"]["answer"])
        self.assertFalse(checks["before_the_pin_listwallets_is_refused"])

    def test_a_panel_over_the_pin_pad_fails_and_is_closed(self) -> None:
        popup = {"event": "screen", "popup": True, "screen": "TransactionScreen"}
        asked, checks = self.judge(Closed(screens=[popup]))
        self.assertEqual([s["screens"] for s in asked.values()], [1] * len(self.REQUESTS))
        self.assertFalse(checks["no_screen_opens_over_the_pin_pad"])

    def test_what_the_console_says_of_the_wallet_before_the_pin(self) -> None:
        self.assertTrue(journey.no_key_asked_before_the_pin({}))
        self.assertTrue(journey.no_key_asked_before_the_pin({"is_locked": {"calls": 7}}))
        self.assertFalse(journey.no_key_asked_before_the_pin({"phrase": {"calls": 1}}), "phrase asked before the PIN")
        self.assertFalse(
            journey.no_key_asked_before_the_pin({"phrase": {"calls": 2}, "is_locked": {"calls": 7}}),
            "phrase asked before the PIN",
        )
        self.assertFalse(journey.no_key_asked_before_the_pin({"load_mnemonic": {"calls": 1}}), "a key was loaded")
        self.assertFalse(
            journey.no_key_asked_before_the_pin({"fingerprint": {"calls": 1}}),
            "the key was asked for its fingerprint",
        )
        self.assertFalse(journey.no_key_asked_before_the_pin({"sign": {"calls": 1}}), "something was signed")


class TheWallets(unittest.TestCase):
    def test_the_answer_of_the_legacy_is_read_and_a_refusal_names_none(self) -> None:
        self.assertEqual(journey.wallets_named('["Default", "Registered"]'), ["Default", "Registered"])
        self.assertEqual(journey.wallets_named(REFUSAL), [])
        self.assertEqual(journey.wallets_named("not json"), [])
        self.assertEqual(journey.wallets_named('{"Default": true}'), [])


class Core:
    """What Core is to the journey: it says whether the transaction was signed right."""

    def __init__(self, verdict: dict) -> None:
        self.judged: list[str] = []
        self.verdict = verdict
        self.wallet = "watcher"

    def psbt(self) -> str:
        return "cHNiP8"

    def judge(self, signed: str) -> dict:
        self.judged.append(signed)
        return dict(self.verdict)


class SignedOnce:
    """A device with its key that answers a transaction by signing it (`taps` taps of Confirm)."""

    def __init__(self, taps: int = 1, signed: str = "cHNiP8signed") -> None:
        self.taps, self.signed, self.sent = taps, signed, []
        self.room = tempfile.TemporaryDirectory(prefix="specte-signed-")
        self.out = Path(self.room.name)
        self.picture = lambda name: None  # noqa: E731

    def ask(self, line: str, timeout: float = 60.0):
        sent = json.loads(line)
        self.sent.append(sent)
        ack = {"event": "ack", "ok": True}
        if sent["cmd"] == "host":
            self.asked = sent["request"]
            if self.taps:
                return [{"event": "screen", "popup": True}], ack
        elif self.taps > 0:
            self.taps -= 1
        if self.taps:
            return [{"event": "screen", "popup": False}], ack
        return [{"event": "host", "result": self.signed}], ack


class TheSignatureIsJudgedByCore(unittest.TestCase):
    def test_what_the_device_signed_is_what_core_judges(self) -> None:
        core = Core({"complete": True, "mempool": True, "txid": "ab", "confirmations": 1})
        device = SignedOnce(taps=2)
        record = {}
        self.assertEqual(journey.sign(device, core, record, psbt="cHNiP8given"), core.verdict)
        self.assertEqual(core.judged, ["cHNiP8signed"], "the bytes of the device went to Core, and nothing else")
        self.assertEqual(device.asked, "sign cHNiP8given", "the transaction given is the one asked")

    def test_a_device_that_refuses_to_sign_ends_the_journey(self) -> None:
        core = Core({"complete": True})
        with self.assertRaises(journey.JourneyError) as refused:
            journey.sign(SignedOnce(signed="error: unknown-derivation"), core, {}, psbt="cHNiP8")
        self.assertIn("refused to sign", str(refused.exception))
        self.assertEqual(core.judged, [], "Core was asked nothing")

    def test_eight_taps_and_the_journey_ends(self) -> None:
        core = Core({"complete": True})
        with self.assertRaises(journey.JourneyError):
            journey.sign(SignedOnce(taps=9), core, {})


class NoJourneyIsKnown(unittest.TestCase):
    """The defect of the power cycle is gone: the loopback keeps the PIN set before (#384, the
    keystore at rest on an image of the flash), and the journey counts whole."""

    def test_no_journey_is_known_and_the_power_cycle_names_what_fixed_it(self) -> None:
        self.assertEqual(journey.KNOWN, {})
        self.assertEqual(journey.FIXED["power-cycle"], "#384")

    def test_the_journey_is_registered_with_the_card(self) -> None:
        self.assertIn("power-cycle", journey.PROBES)
        self.assertIn("power-cycle", journey.CARD_PROBES)
        self.assertEqual(journey.CARD_PROBES, ("sd-host", "power-cycle"))

    def test_nothing_is_known_so_no_check_is_excused(self) -> None:
        checks = {"asks_for_the_pin": False}
        record = {"name": "power-cycle", "checks": checks, "seconds": 1.2}
        self.assertFalse(journey.known_defect("power-cycle", record))
        self.assertFalse(journey.known_is_stale("power-cycle", record))
        line = journey.judge_probe("power-cycle", record)
        self.assertNotIn("KNOWN", line)
        self.assertFalse(record["ok"])
        self.assertFalse(journey.run_ok({"journeys": [record]}), "a failing check fails the run")


class ThePinIsTypedAsOftenAsTheDeviceAsks(unittest.TestCase):
    """`enter_the_pin` with a stand-in for the device: the screens it answers to the lines
    sent in a row are written here (the last one again where more lines come), and every line
    it was sent is kept."""

    class Pad:
        def __init__(self, answers: list[dict]) -> None:
            self.answers = answers
            self.sent: list[dict] = []

        def command(self, line: str, timeout: float = 60.0) -> dict:
            self.sent.append(json.loads(line))
            return self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]

    MENU = {"event": "screen", "template": "menu", "title": "What do you want to do?"}
    CONFIRM = {"event": "screen", "template": "pin", "screen": "PinScreen", "title": "Confirm your PIN code"}

    def test_a_device_that_keeps_its_pin_is_asked_once(self) -> None:
        # the device of the loopback since #384: the image of the flash holds the PIN, the
        # entry opens the device
        device = self.Pad([self.MENU])
        self.assertEqual(journey.enter_the_pin(device), 1)
        self.assertEqual([sent["cmd"] for sent in device.sent], ["pin"])

    def test_a_device_that_keeps_nothing_asks_for_one_twice(self) -> None:
        # the device without an image of the flash: the entry is taken for the confirmation
        # of the PIN chosen, and the second opens the device
        device = self.Pad([self.CONFIRM, self.MENU])
        self.assertEqual(journey.enter_the_pin(device), 2)
        self.assertEqual([sent["cmd"] for sent in device.sent], ["pin", "pin"])

    def test_an_alert_over_the_pad_is_left_to_the_journey(self) -> None:
        # the alert of a wrong PIN after one entry: said as typed once, and the journey goes
        # on to what the device shows
        alert = {"event": "screen", "template": "alert", "title": "PIN error"}
        device = self.Pad([alert])
        self.assertEqual(journey.enter_the_pin(device), 1)
        self.assertEqual(len(device.sent), 1)

    def test_the_journey_goes_on_from_the_menu_the_pin_opens(self) -> None:
        device = self.Pad([self.MENU, {"event": "screen", "template": "menu", "title": "Tools"}])
        screen = journey.pin_and_enter(device, "Enter recovery phrase")
        self.assertEqual(screen.get("title"), "Tools")
        self.assertEqual(device.sent[-1], {"cmd": "click", "text": "Enter recovery phrase"})


class KnownSaysTheDefectAlone(unittest.TestCase):
    """A journey is said known only where the checks that fail are the defect's own. No journey
    is known (`KNOWN` is empty since #384): the mechanism is judged with a stand-in entry, put
    in `KNOWN` for the tests of this class alone and taken out after."""

    # the stand-in: a journey of nobody, with the two checks the defect of the power cycle had
    STAND_IN = {
        "a-journey": {
            "why": "a stand-in for a defect the port still has",
            "checks": ("the_pin_set_before_is_the_one_asked_for", "a_key_offered_is_kept"),
        },
    }
    DEFECT = {"the_pin_set_before_is_the_one_asked_for": False, "a_key_offered_is_kept": False}

    def setUp(self) -> None:
        patcher = mock.patch.dict(journey.KNOWN, self.STAND_IN, clear=True)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_the_checks_of_the_defect_alone_are_known(self) -> None:
        self.assertTrue(journey.known_defect("a-journey", {"checks": {**self.DEFECT, "asks_for_the_pin": True}}))

    def test_an_invariant_that_fails_is_not_known(self) -> None:
        for check in ("asks_for_the_pin", "the_identity_is_the_one_of_before", "before_the_pin_sign_is_refused",
                      "no_key_was_loaded_before_the_pin", "core_mined", "the_stop_is_abrupt"):
            self.assertFalse(journey.known_defect("a-journey", {"checks": {**self.DEFECT, check: False}}), check)

    def test_a_journey_that_went_wrong_is_not_known(self) -> None:
        self.assertFalse(journey.known_defect("a-journey", {"checks": self.DEFECT, "error": "JourneyError: no answer"}))

    def test_another_journey_is_never_known(self) -> None:
        self.assertFalse(journey.known_defect("reset", {"checks": {"asks_for_a_pin": False}}))

    def test_a_known_defect_whose_checks_all_pass_is_stale_and_fails(self) -> None:
        all_pass = {"the_pin_set_before_is_the_one_asked_for": True, "a_key_offered_is_kept": True, "asks_for_the_pin": True}
        record = {"name": "a-journey", "checks": all_pass, "seconds": 1.2}
        self.assertFalse(journey.known_defect("a-journey", record))
        self.assertTrue(journey.known_is_stale("a-journey", record))
        line = journey.judge_probe("a-journey", record)
        self.assertNotIn("KNOWN FAIL", line)
        self.assertNotIn("PASS", line)
        self.assertIn("KNOWN is stale: the defect of a-journey is gone, remove its entry", line)
        self.assertFalse(record["ok"], "a stale KNOWN entry is not a silent PASS")
        self.assertNotIn("known", record, "a stale KNOWN entry does not count as KNOWN FAIL")
        self.assertFalse(journey.run_ok({"journeys": [record]}), "the run exits non-zero when KNOWN is stale")

    def test_only_some_of_the_known_checks_failing_stays_known_fail(self) -> None:
        # one of the known checks fails and the other passes: stays KNOWN FAIL, and does not
        # fail the run (what the power cycle was between #338, step (a), and #384)
        checks = {"the_pin_set_before_is_the_one_asked_for": False, "a_key_offered_is_kept": True, "asks_for_the_pin": True}
        record = {"name": "a-journey", "checks": checks, "seconds": 1.2}
        self.assertTrue(journey.known_defect("a-journey", record))
        self.assertFalse(journey.known_is_stale("a-journey", record))
        line = journey.judge_probe("a-journey", record)
        self.assertIn("KNOWN FAIL", line)
        self.assertNotIn("stale", line)
        self.assertIn("known", record)
        self.assertFalse(record["ok"])
        self.assertTrue(journey.run_ok({"journeys": [record]}), "partial KNOWN FAIL still exits 0")

    def test_the_stand_in_is_taken_out_with_the_class(self) -> None:
        self.assertEqual(set(journey.KNOWN), {"a-journey"})


class TheLoopbackIsGivenItsFlash(unittest.TestCase):
    def test_loopback_more_gives_card_wire_and_flash_where_needed(self) -> None:
        import argparse

        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory)
            flash = f"{journey.FLASH_FLAG}={out / journey.FLASH_NAME}"
            pc = journey.loopback_more(argparse.Namespace(real=True, card=False, probe="power-cycle", out=out))
            # since #384 the flash follows the card: the device keeps its PIN from start to start
            self.assertEqual(pc, ["--wallet=real", f"--sd={out / 'card.img'}", flash])
            both = journey.loopback_more(argparse.Namespace(real=True, card=True, probe="usb-sign", out=out))
            self.assertEqual(both[:2], ["--wallet=real", f"--sd={out / 'card.img'}"])
            self.assertTrue(both[2].startswith(f"{journey.USB_FLAG}=127.0.0.1:"), both)
            self.assertEqual(both[-1], flash)
            self.assertEqual(len(both), 4, both)

    def test_the_flash_is_last_after_the_wire_and_the_source_of_codes(self) -> None:
        import argparse

        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory)
            scanner = journey.loopback_more(argparse.Namespace(real=True, card=False, probe="qr-sign", out=out, via="scanner"))
            self.assertEqual(scanner[0], "--wallet=real")
            self.assertTrue(scanner[1].startswith(f"{journey.SCANNER_FLAG}=127.0.0.1:"), scanner)
            self.assertEqual(scanner[2], f"{journey.FLASH_FLAG}={out / journey.FLASH_NAME}")
            bare = journey.loopback_more(argparse.Namespace(real=False, card=False, probe="export", out=out))
            self.assertEqual(bare, [f"{journey.FLASH_FLAG}={out / journey.FLASH_NAME}"], "a run without the card or a wire has the flash alone")

    def test_the_start_names_the_card_and_the_flash_it_was_given(self) -> None:
        """The command of the loopback carries each image as the example reads it (`--sd=`, `--flash=`)."""
        with tempfile.TemporaryDirectory() as directory:
            image, flash = Path(directory) / "card.img", Path(directory) / "flash.img"
            sdcard.make(image)
            read, write = os.pipe()
            seen: dict = {}

            class Stand:
                def __init__(self, command, **_):
                    seen["command"] = command
                    self.stdout = os.fdopen(write, "w")

                def wait(self, timeout=None):
                    return 0

                def poll(self):
                    return 0

            real = journey.subprocess.Popen
            journey.subprocess.Popen = Stand
            try:
                journey.LoopbackPort("regtest", more=["--wallet=real", f"--sd={image}", f"--flash={flash}"])
            finally:
                journey.subprocess.Popen = real
                os.close(read)
            self.assertEqual(seen["command"][-3:], ["--wallet=real", f"--sd={image}", f"--flash={flash}"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
