#!/usr/bin/env python3
"""The card as a host: a request opened from a file of the card, and the answer written next to it (#136).

The loopback of the device crate runs with the real wallet and `--sd=<image>`; the tests put on
the image what wallet software leaves on a card, tap `Open SD card file` from the main menu, and
read the image back with the DOS tools (`sdcard.py`): the list of the files, the prompt after the
write, the name and the bytes of the answer, and `fsck.fat -n` clean. The expectations are the
legacy's own `SDHost` under CPython (`legacy_files.CardHost`): `select_file` over the same card,
`completed_filename`, the prompts of `send_data`, and the error it raises for a card without a
file. Nothing here is the Rust under test judging itself.

The oracle itself is held to what the source of the legacy says, line by line
(src/hosts/sd.py:43-142): the order of the list, where a name is cut, the name of an answer, the
word of the command a `.psbt` gets, the prompt of a file that is there already.

Needs `mkfs.vfat`, `mtools` and `fsck.fat` on the host; the tests that need the tree of the
legacy are skipped where it is not (`SPECTER_LEGACY_ROOT`, as the harness finds it).
`SPECTE_LOOPBACK` names a loopback built beforehand; else the example is built once.
"""

from __future__ import annotations

import shutil
import tempfile
import unittest
from pathlib import Path

from test_sdcard import FINGERPRINT, legacy_there, scratch, tools_there, unlocked  # noqa: E402
import legacy_files  # noqa: E402
import sdcard  # noqa: E402

OPEN = "Open SD card file"
REQUEST = "sparrow.psbt"
PLAIN = "fingerprint.txt"
IGNORED = "notes.md"
LONG = "abcdefghijklmnopqrstuvwxyz0123456789.txt"
NO_FILES = "\n\nNo matching files found on the SD card\nAllowed: .psbt, .txt, .json"
SAVED = "\n\nProcessed request is saved to\n\n%s\n\nShow as QR code?"


def texts(shown: dict) -> list[str]:
    return [button.get("text") for button in shown.get("buttons") or []]


class TheOracle(unittest.TestCase):
    """What the legacy's host of the card says, held to its source (src/hosts/sd.py)."""

    def setUp(self):
        if not legacy_there():
            self.skipTest(f"the tree of the legacy is not at {legacy_files.ROOT}")
        self.legacy = legacy_files.Legacy()

    def host(self, files: dict[str, bytes]) -> legacy_files.CardHost:
        return legacy_files.CardHost(self.legacy, files, FINGERPRINT)

    def test_the_list_is_the_one_the_legacy_makes(self):
        # select_file, :71-100: the files whose name ends with one of the extensions whatever
        # their case, regular files alone, in one sort; a section per extension in the order
        # asked for; a section without a file is its line alone, in place of its title.
        files = {REQUEST: b"x", "A.PSBT": b"x", PLAIN: b"x", LONG: b"x", IGNORED: b"x", "wallet.JSON": b"{}"}
        wanted = self.host(files).select_file()
        self.assertEqual(wanted, {
            "title": "Select a file",
            "buttons": [
                (None, ".psbt files"),
                ("/sd/A.PSBT", "A.PSBT"),
                (f"/sd/{REQUEST}", REQUEST),
                (None, ".txt files"),
                (f"/sd/{LONG}", "abcdefghijklmnopqr...23456789.txt"),
                (f"/sd/{PLAIN}", PLAIN),
                (None, ".json files"),
                ("/sd/wallet.JSON", "wallet.JSON"),
            ],
            "last": (None, "Cancel"),
        })

    def test_a_card_without_a_file_is_the_error_of_the_legacy(self):
        # :80-82: raised before the menu, with the extensions the host was asked for
        self.assertEqual(self.host({IGNORED: b"x", "sparrow.psbtx": b"x"}).select_file(), NO_FILES)
        self.assertEqual(self.host({}).select_file(), NO_FILES)

    def test_the_name_of_an_answer_is_the_legacy_s(self):
        # completed_filename, :102-111: every `.psbt` of the name is replaced where the name
        # ends with it, whatever its case is not asked; anything else takes `completed.<fp>`
        # before its last part
        host = self.host({})
        self.assertEqual(host.completed_filename(REQUEST), f"sparrow.signed.{FINGERPRINT}.psbt")
        self.assertEqual(host.completed_filename("/sd/fingerprint.txt"), f"fingerprint.completed.{FINGERPRINT}.txt")
        self.assertEqual(host.completed_filename("X.PSBT"), f"X.completed.{FINGERPRINT}.PSBT")
        self.assertEqual(host.completed_filename("two.psbt.psbt"), f"two.signed.{FINGERPRINT}.psbt.signed.{FINGERPRINT}.psbt")
        self.assertEqual(host.completed_filename("README"), f"README.completed.{FINGERPRINT}")

    def test_a_name_is_cut_where_the_legacy_cuts_it(self):
        # truncate, :66-69: whole up to 33 characters, then the first 18, `...`, the last 12
        host = self.host({})
        whole = "abcdefghijklmnopqrstuvwxyz012.txt"
        cut = "abcdefghijklmnopqrstuvwxyz0123.txt"
        self.assertEqual((len(whole), len(cut)), (33, 34))
        self.assertEqual(host.truncate(whole), whole)
        self.assertEqual(host.truncate(cut), "abcdefghijklmnopqr...wxyz0123.txt")

    def test_the_request_of_a_psbt_has_the_word_of_the_command_once(self):
        # get_data, :43-64: `sign ` before what a name ending in `.psbt` holds, where it does
        # not start with it; the case of the name counts here and did not in the list
        psbt = b"cHNidP8BAHECAAAAAQ"
        host = self.host({REQUEST: psbt, "A.PSBT": psbt, "told.psbt": b"sign " + psbt, PLAIN: b"fingerprint"})
        self.assertEqual(host.request_of(REQUEST), b"sign " + psbt)
        self.assertEqual(host.request_of("A.PSBT"), psbt)
        self.assertEqual(host.request_of("told.psbt"), b"sign " + psbt)
        self.assertEqual(host.request_of(PLAIN), b"fingerprint")

    def test_an_answer_is_written_under_the_name_and_the_prompts_are_asked(self):
        # send_data, :114-142: a file that is there already is asked about and nothing is
        # written where the answer is no; then the write and the prompt that tells of it
        answer = FINGERPRINT.encode()
        host = self.host({PLAIN: b"fingerprint"})
        name = f"{PLAIN[:-4]}.completed.{FINGERPRINT}.txt"
        host.request_of(PLAIN)
        self.assertEqual(host.send(answer), [("Success!", SAVED % name)])
        self.assertEqual(host.card[name], answer)
        host.request_of(PLAIN)
        self.assertEqual(host.send(b"new", False), [("Overwrite?", f"File {name} exists. Overwrite?")])
        self.assertEqual(host.card[name], answer, "nothing is written where the user backs out")
        host.request_of(PLAIN)
        self.assertEqual(host.send(b"new", [True, False]), [("Overwrite?", f"File {name} exists. Overwrite?"), ("Success!", SAVED % name)])
        self.assertEqual(host.card[name], b"new")


class TheCardAsHostOfTheLoopback(unittest.TestCase):
    """The device with an image in its slot, held to the legacy on the same card."""

    @classmethod
    def setUpClass(cls):
        if not tools_there():
            raise unittest.SkipTest("mkfs.vfat, mtools and fsck.fat are needed")
        if not legacy_there():
            raise unittest.SkipTest(f"the tree of the legacy is not at {legacy_files.ROOT}")

    def setUp(self):
        self.here = Path(tempfile.mkdtemp(prefix="sdhost-", dir=scratch()))
        self.legacy = legacy_files.Legacy()

    def tearDown(self):
        shutil.rmtree(self.here, ignore_errors=True)

    def image(self, files: dict[str, bytes]) -> tuple[Path, dict[str, bytes]]:
        made = sdcard.make(self.here / "card.img", mib=2)
        for name, content in files.items():
            sdcard.put(made, name, content)
        return made, files

    def test_the_list_is_the_legacy_s_and_the_answer_is_written_under_its_name(self):
        files = {REQUEST: b"cHNidP8BAHECAAAAAQ", PLAIN: b"fingerprint", IGNORED: b"of another kind"}
        image, files = self.image(files)
        wanted = self.legacy and legacy_files.CardHost(self.legacy, files, FINGERPRINT)
        expected = wanted.select_file()
        self.assertIsInstance(expected, dict)
        loop = unlocked(f"--sd={image}")
        try:
            listing = loop.click(OPEN)
            self.assertEqual((listing.get("title"), listing.get("template")), ("Select a file", "menu"))
            self.assertEqual(texts(listing), [text for value, text in expected["buttons"] if value is not None] + [expected["last"][1]])
            self.assertEqual(listing.get("labels"), [text.upper() for value, text in expected["buttons"] if value is None])
            self.assertFalse(listing.get("popup"))
            # Cancel: nothing was asked of the wallet and nothing written
            back = loop.click("Cancel")
            self.assertEqual((back.get("title"), texts(back)[:1]), ("What do you want to do?", ["Wallets"]))
            self.assertEqual({entry.name: entry.size for entry in sdcard.list_(image)}, {name: len(content) for name, content in files.items()})
            # a request that needs no screen: the answer is the device's own, written at once
            fingerprint = loop.host("fingerprint")
            loop.click(OPEN)
            saved = loop.click(PLAIN)
            name = wanted.completed_filename(PLAIN)
            wanted.request_of(PLAIN)
            self.assertEqual([(saved.get("title"), saved.get("message"))], wanted.send(fingerprint.encode()))
            back = loop.click("Cancel")
            self.assertEqual(back.get("title"), "What do you want to do?")
        finally:
            loop.close()
        self.assertEqual(sdcard.cat(image, name), fingerprint.encode())
        self.assertEqual({entry.name: entry.size for entry in sdcard.list_(image)}, {name: len(content) for name, content in files.items()} | {name: len(fingerprint)})
        self.assertEqual(sdcard.fsck(image)[0], 0)

    def test_a_card_without_a_file_is_the_error_of_the_legacy(self):
        image, files = self.image({IGNORED: b"of another kind"})
        expected = legacy_files.CardHost(self.legacy, files, FINGERPRINT).select_file()
        self.assertEqual(expected, NO_FILES)
        loop = unlocked(f"--sd={image}")
        try:
            alert = loop.click(OPEN)
            self.assertEqual((alert.get("template"), alert.get("title"), alert.get("message"), texts(alert)), ("alert", "Host error", expected, ["OK"]))
            closed = loop.click("OK")
            self.assertEqual(closed.get("title"), "What do you want to do?")
        finally:
            loop.close()
        self.assertEqual({entry.name for entry in sdcard.list_(image)}, {IGNORED})

    def test_without_a_card_the_way_is_the_error_of_the_legacy(self):
        # reset_and_mount, :26-33: `HostError("SD card is not inserted")`, before the list
        loop = unlocked()
        try:
            alert = loop.click(OPEN)
            self.assertEqual((alert.get("title"), alert.get("message"), texts(alert)), ("Host error", "SD card is not inserted", ["OK"]))
            closed = loop.click("OK")
            self.assertEqual(closed.get("title"), "What do you want to do?")
        finally:
            loop.close()


if __name__ == "__main__":
    unittest.main()
