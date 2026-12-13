#!/usr/bin/env python3
"""The card of the port is an image, and what the device writes to it is what the legacy writes (#136).

The loopback of the device crate runs with the real wallet and `--sd=<image>`; the tests drive
one save of each kind through its lines and read the image back with the DOS tools
(`sdcard.py`): the name of the file, its bytes, none more and none missing, and `fsck.fat -n`
clean. The expectations are the legacy's own functions under CPython (`legacy_files.py`), run
on the test mnemonic of the stories: nothing here is the Rust under test judging itself.

Without `--sd` the same drive ends in the error of the legacy. A corrupt image, an image with
no room and a card that fails between the question and the write show an error and no success,
and the file is as it was.

Needs `mkfs.vfat`, `mtools` and `fsck.fat` on the host; the tests that need the tree of the
legacy are skipped where it is not (`SPECTER_LEGACY_ROOT`, as the harness finds it).
`SPECTE_LOOPBACK` names a loopback built beforehand; else the example is built once.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import sdcard  # noqa: E402
from console import ANSWER_OF, LoopbackPort, event_of  # noqa: E402
import legacy_files  # noqa: E402
import card_drives  # noqa: E402

WORDS = legacy_files.TEST_WORDS
FINGERPRINT = "73c5da0a"  # of the test mnemonic, as the stories record it
TOOLS = [shutil.which(tool) for tool in ("mkfs.vfat", "mdir", "mtype", "mcopy", "fsck.fat")]


def scratch() -> str | None:
    """Where the tests keep their images: the place the host gives for temporary files."""
    return "/tmp/opencode" if Path("/tmp/opencode").is_dir() else None


def tools_there() -> bool:
    return all(TOOLS)


def legacy_there() -> bool:
    try:
        legacy_files.Legacy()
    except (FileNotFoundError, ImportError, OSError):
        return False
    return True


class Loop:
    """The loopback behind its lines: a line goes in, its events come out."""

    def __init__(self, *more: str):
        built = os.environ.get("SPECTE_LOOPBACK")
        self.port = LoopbackPort("regtest", quiet_seconds=2.0, more=["--wallet=real", *more])
        self.opening = self.until_screen()

    def until_screen(self) -> dict:
        while True:
            raw = self.port.readline()
            if raw is None:
                raise AssertionError("the loopback said no screen")
            event = event_of(raw)
            if event and event.get("event") == "screen":
                return event

    def ask(self, line: str) -> list[dict]:
        """One line and what answered, up to its acknowledgement (or its event for a control line)."""
        self.port.send(line)
        events: list[dict] = []
        while True:
            raw = self.port.readline()
            if raw is None:
                raise AssertionError(f"no answer to {line[:80]}")
            event = event_of(raw)
            if event is None:
                continue
            events.append(event)
            if event.get("event") == "ack" or (line in ANSWER_OF and event.get("event") == ANSWER_OF[line]):
                return events

    def command(self, line: str) -> dict:
        events = self.ask(line)
        ack = events[-1]
        assert ack.get("event") == "ack" and ack.get("ok"), f"{line} was refused: {ack}"
        return next((event for event in reversed(events) if event.get("event") == "screen"), {})

    def click(self, text: str) -> dict:
        return self.command(json.dumps({"cmd": "click", "text": text}))

    def screen(self) -> dict:
        return self.command(json.dumps({"cmd": "screen"}))

    def host(self, request: str) -> str:
        events = self.ask(json.dumps({"cmd": "host", "request": request}))
        answers = [event for event in events if event.get("event") == "host"]
        assert answers, f"the device did not answer {request}"
        return answers[-1]["result"]

    def control(self, line: str) -> dict:
        return self.ask(line)[-1]

    def close(self) -> None:
        self.port.close()


def unlocked(*more: str) -> Loop:
    """A loopback with the test mnemonic for key, on its main menu."""
    loop = Loop(*more)
    card_drives.unlocked(loop.click, loop.command, WORDS, loop.screen)
    return loop


# The ways to the saves are those of `card_drives.py`, over this loop: `click` is its
# `loop.click`, and the rest is the same.
def way(there):
    return lambda loop: there(loop.click, loop.command)


TO = {
    "wallet": way(card_drives.to_wallet_save),
    "single key": way(card_drives.to_single_key_save),
    "account": way(card_drives.to_account_save),
    "account, Cold Card": lambda loop: card_drives.to_account_save(loop.click, loop.command, "Cold Card (json)"),
    "BIP-85 mnemonic": way(card_drives.to_bip85_save),
    "BIP-85 WIF": lambda loop: card_drives.to_bip85_save(loop.click, loop.command, "WIF key (single private key)"),
    "mnemonic in plaintext": way(card_drives.to_mnemonic_plaintext),
    "mnemonic": way(card_drives.to_mnemonic_save),
}


class TheTools(unittest.TestCase):
    """The image is made and read with the DOS tools alone."""

    def setUp(self):
        if not tools_there():
            self.skipTest("mkfs.vfat, mtools and fsck.fat are needed")
        self.here = Path(tempfile.mkdtemp(prefix="sdcard-", dir=scratch()))

    def tearDown(self):
        shutil.rmtree(self.here, ignore_errors=True)

    def test_make_list_put_cat_get_and_fsck(self):
        image = sdcard.make(self.here / "card.img", mib=2)
        self.assertEqual(sdcard.list_(image), [])
        self.assertEqual(sdcard.fsck(image)[0], 0)
        for name, content in [("Default.json", b'{"descriptor": "x", "label": "Default"}'),
                              ("bip85-73c5da0a-mnemonic-12-1.txt", "the words, and nothing else".encode()),
                              ("crlf.txt", b"line\r\nnext\r\n\r\n"),
            ("xprv", b"no extension")]:
            sdcard.put(image, name, content)
            self.assertEqual(sdcard.cat(image, name), content, name)
        sdcard.put(image, "from-host.txt", self.write("host.txt", b"of the host"))
        self.assertEqual(sdcard.get(image, "from-host.txt"), b"of the host")
        listed = {entry.name: (entry.directory, entry.size) for entry in sdcard.list_(image)}
        self.assertEqual(listed, {
            "Default.json": (False, 39),
            "bip85-73c5da0a-mnemonic-12-1.txt": (False, 27),
            # a name that is 8.3 already is listed as the card holds it: as mdir prints it
            "crlf.txt": (False, 14),
            "xprv": (False, 12),
            "from-host.txt": (False, 11),  # copied under another name than its file
        })
        code, said = sdcard.fsck(image)
        self.assertEqual(code, 0, said)

    def write(self, name: str, content: bytes) -> Path:
        path = self.here / name
        path.write_bytes(content)
        return path

    def test_a_file_that_is_not_a_volume_is_refused(self):
        plain = self.write("plain.img", b"not a volume" * 100)
        for call in (sdcard.list_, sdcard.cat, sdcard.fsck):
            with self.assertRaises(sdcard.NotAVolume, msg="with a clear error"):
                call(plain, "x.txt") if call is sdcard.cat else call(plain)
        made = sdcard.make(self.here / "card.img", mib=1)
        damaged = bytearray(made.read_bytes())
        damaged[:512] = bytes(512)  # the boot sector, gone
        broken = self.write("broken.img", bytes(damaged))
        self.assertFalse(sdcard.is_volume(broken))
        with self.assertRaises(sdcard.NotAVolume):
            sdcard.list_(broken)
        # a file that is not on a volume: said as a failure of a tool, which a journey catches
        with self.assertRaises(sdcard.DosFailed):
            sdcard.cat(made, "no-such.txt")
        # the command says it on its own line, and its exit code is 2
        said = subprocess.run([sys.executable, str(HERE / "sdcard.py"), "list", str(broken)], capture_output=True, text=True)
        self.assertEqual(said.returncode, 2)
        self.assertIn("not a FAT volume", said.stderr)

    def test_the_legacy_gives_its_own_files(self):
        if not legacy_there():
            self.skipTest(f"the tree of the legacy is not at {legacy_files.ROOT}")
        files = legacy_files.files_of()
        self.assertEqual(sorted(files), sorted([
            "Default.json", "specter-diy-73c5da0a-0-all.txt", "ckcc-73c5da0a-0-all.json",
            "bip85-73c5da0a-mnemonic-12-1.txt", "bip85-73c5da0a-wif-1.txt", "bip85-73c5da0a-xprv-1.txt",
            "bip85-73c5da0a-hex-32-1.txt", "73c5da0a-84h-1h-0h.txt", "abandon.txt",
        ]))
        # no newline at the end of a text the legacy writes in one `write`, one after every
        # line of the account file of Specter-DIY
        self.assertFalse(files["Default.json"].endswith(b"\n"))
        self.assertTrue(files["specter-diy-73c5da0a-0-all.txt"].endswith(b"\n"))
        self.assertEqual(files["specter-diy-73c5da0a-0-all.txt"].count(b"\n"), 6)
        self.assertEqual(json.loads(files["Default.json"])["label"], "Default")
        self.assertTrue(json.loads(files["Default.json"])["descriptor"].endswith("/0/*)#evh9fu0w"))
        # BIP-85 as the firmware derives it (#171): the published one, through its embit
        self.assertEqual(files["bip85-73c5da0a-mnemonic-12-1.txt"],
                         b"sing slogan bar group gauge sphere rescue fossil loyal vital model desert")
        # the one key is the text of the screen: the origin, then the key in the version of
        # its account type (vpub: BIP-84 on testnet), as `save_to_sd` returns it
        self.assertTrue(files["73c5da0a-84h-1h-0h.txt"].startswith(b"[73c5da0a/84h/1h/0h]vpub"), files["73c5da0a-84h-1h-0h.txt"])
        self.assertEqual(len(files["73c5da0a-84h-1h-0h.txt"]), 131)
        self.assertEqual(files["bip85-73c5da0a-hex-32-1.txt"], b"1cbcb9200cc786c83bc6307b112d113fb1f8426ca52aa1acdad4bb8b29a52169")
        cold = json.loads(files["ckcc-73c5da0a-0-all.json"])
        self.assertEqual((cold["xfp"], cold["account"], cold["chain"]), ("73c5da0a", 0, "XTN"))
        self.assertEqual(list(cold)[:4], ["xpub", "xfp", "account", "chain"])


@unittest.skipUnless(tools_there(), "mkfs.vfat, mtools and fsck.fat are needed")
class TheCardOfTheLoopback(unittest.TestCase):
    """The loopback with the real wallet and an image: what it writes is the legacy's."""

    @classmethod
    def setUpClass(cls):
        from loopback_console import build_loopback

        cls.built = os.environ.get("SPECTE_LOOPBACK")
        if cls.built is None:
            os.environ["SPECTE_LOOPBACK"] = build_loopback()[0]
        cls.here = Path(tempfile.mkdtemp(prefix="sdcard-loop-", dir=scratch()))

    @classmethod
    def tearDownClass(cls):
        if cls.built is None:
            del os.environ["SPECTE_LOOPBACK"]
        shutil.rmtree(cls.here, ignore_errors=True)

    def image(self, mib: int = 8) -> Path:
        return sdcard.make(Path(tempfile.mkdtemp(prefix="img-", dir=self.here)) / "card.img", mib=mib)

    def test_every_save_writes_the_file_of_the_legacy(self):
        if not legacy_there():
            self.skipTest(f"the tree of the legacy is not at {legacy_files.ROOT}")
        image = self.image()
        loop = unlocked(f"--sd={image}")
        try:
            self.assertEqual(loop.control("!identity")["storage"], "image")
            self.assertIs(loop.control("!status")["sd"], True)
            self.assertEqual(sdcard.list_(image), [], "the card starts empty")
            alerts = card_drives.every_save(loop.click, loop.command, loop.screen, FINGERPRINT, WORDS.split()[0])
        finally:
            loop.close()
        wanted = legacy_files.files_of()
        self.assertEqual(
            {entry.name: entry.size for entry in sdcard.list_(image)},
            {name: len(content) for name, content in wanted.items()},
        )
        for name, content in wanted.items():
            self.assertEqual(sdcard.cat(image, name), content, name)
        expected_alerts = card_drives.expected_alerts(FINGERPRINT, WORDS.split()[0])
        self.assertEqual(set(alerts), set(expected_alerts))
        for name, alert in alerts.items():
            self.assertEqual((alert["title"], alert["message"]), expected_alerts[name], name)
            self.assertNotIn("{{", alert["title"], name)
            self.assertNotIn("{{", alert["message"], name)
        self.assertEqual(sdcard.fsck(image)[0], 0)

    def test_a_range_of_accounts_writes_the_files_of_the_legacy(self):
        # "Export multiple accounts" (src/apps/xpubs/xpubs.py:111-135, :163-206): accounts 1
        # to 3 in one file in the format of Specter-DIY, then one file per account in the
        # format of Cold Card. No story drives it: the bytes are the legacy's own functions'.
        if not legacy_there():
            self.skipTest(f"the tree of the legacy is not at {legacy_files.ROOT}")
        legacy = legacy_files.Legacy()
        one = legacy.accounts_file(legacy_files.TEST_WORDS, "regtest", 1, 3, "specter-diy")
        many = legacy.accounts_file(legacy_files.TEST_WORDS, "regtest", 1, 3, "ckcc")
        image = self.image()
        loop = unlocked(f"--sd={image}")
        try:
            alert = card_drives.to_range_save(loop.click, loop.command, "3", "1", "Specter-DIY (plaintext)")
            self.assertEqual((alert["title"], alert["message"]), ("Success!", f"File was successfully saved under:\n\n{one[0][0]}"))
            card_drives.back_from_range(loop.click, loop.screen)
            alert = card_drives.to_range_save(loop.click, loop.command, "1", "3", "Cold Card (json)")
            self.assertEqual((alert["title"], alert["message"]), ("Success!", "All accounts are saved to corresponding files."))
            card_drives.back_from_range(loop.click, loop.screen)
        finally:
            loop.close()
        wanted = dict(one + many)
        self.assertEqual({entry.name: entry.size for entry in sdcard.list_(image)}, {name: len(content) for name, content in wanted.items()})
        for name, content in wanted.items():
            self.assertEqual(sdcard.cat(image, name), content, name)
        self.assertEqual(sdcard.fsck(image)[0], 0)

    def test_a_full_root_directory_shows_no_room_and_the_card_stays_clean(self):
        # The root directory of FAT12 and FAT16 holds a fixed count of entries (512 on this
        # image), and a file takes two or more: a card can take no new file while its
        # clusters are free. It is filled from the host with empty files, an entry each,
        # with `Default.json` among them, old. A new file is refused by the device with the
        # error of a card without room; so is the replacement of `Default.json`, which stays
        # as it was (the legacy truncates it where it is). The card is as it was, and clean.
        if not legacy_there():
            self.skipTest(f"the tree of the legacy is not at {legacy_files.ROOT}")
        image = self.image()
        sdcard.put(image, "Default.json", b"old")
        room = self.here / "entries"
        room.mkdir(exist_ok=True)
        sources = []
        for at in range(600):
            path = room / f"e{at:03}.bin"
            path.write_bytes(b"")
            sources.append(str(path))
        # mcopy stops at the file the directory cannot take
        subprocess.run(["mcopy", "-i", str(image), *sources, "::/"], capture_output=True)
        held = sdcard.list_(image)
        self.assertGreaterEqual(len(held), 500, f"{len(held)} entries: the directory is not what was meant")
        self.assertLess(len(held), 601, "the directory is full: mcopy took them all")
        self.assertGreater(self.free_bytes(image), 4 * 1024 * 1024, "the clusters are free: only the entries are taken")
        loop = unlocked(f"--sd={image}")
        try:
            shown = TO["single key"](loop)
            # the port's today, not the legacy's: the legacy shows `Error!` for an error it
            # did not expect, and has no "the card is full" (#354)
            self.assertEqual((shown["title"], shown["message"]), ("Unknown error", "the card is full"), "a new file does not go in")
            loop.click("OK")
            self.assertTrue(card_drives.main_menu(loop.screen()), "OK on the error returns to the main menu")
            prompt = TO["wallet"](loop)
            self.assertEqual(prompt["title"], "Overwrite?")
            alert = loop.click("Confirm")
            # as above: the port's today (#354)
            self.assertEqual((alert["title"], alert["message"]), ("Unknown error", "the card is full"), "the replacement does not go in either")
            # the way back from here shows the export of the wallet twice: an eighth stale
            # push, on main (#188), which is not of this test
        finally:
            loop.close()
        self.assertEqual([entry.name for entry in sdcard.list_(image)], [entry.name for entry in held])
        self.assertEqual(sdcard.cat(image, "Default.json"), b"old", "the file the card holds is as it was")
        self.assertEqual(sdcard.fsck(image)[0], 0)

    def test_without_a_card_the_saves_show_the_error_of_the_legacy(self):
        """No `--sd`: there is no card, and each save ends in the error the legacy shows.

        The legacy has one handler for every error (`src/specter.py`, `handle_exception`): an
        error it did not expect is its alert titled `Error!`, with "Something unexpected
        happened..." and the traceback; an error of its own is titled by its class. It never
        shows the title `Unknown error` on the panel: that is its answer to the host
        (`src/hosts/usb.py`). The saves the port does not yet answer that way are in the test
        after this one, and in #354."""
        loop = unlocked()
        try:
            self.assertEqual(loop.control("!identity")["storage"], "absent")
            self.assertIs(loop.control("!status")["sd"], False)
            self.assertEqual(TO["wallet"](loop)["title"], "Wallet error")
        finally:
            loop.close()
        for save, title in (
            ("single key", "Error!"),
            ("account", "Application error"),
            ("mnemonic in plaintext", "Keystore error"),
        ):
            loop = unlocked()
            try:
                shown = TO[save](loop)
                self.assertEqual(shown["title"], title, save)
                if title == "Error!":
                    # the save of the single key fails in the mount: an error the legacy did
                    # not expect, as the row of the spec has it (`spec/flows/keys.json`)
                    self.assertTrue(shown["message"].startswith("Something unexpected happened..."), save)
                    self.assertIn("RuntimeError: SD card is not present", shown["message"], save)
            finally:
                loop.close()

    @unittest.expectedFailure
    def test_the_bip85_saves_without_a_card_show_the_error_of_the_legacy(self):
        """The two saves of BIP-85 fail in the mount as the single key's does
        (`src/apps/bip85.py`: `with platform.sdcard as sd`): the legacy shows `Error!`.

        **An expected failure, and strict.** The port shows `Unknown error` there today, with
        the flows of the spec, which carry no error for these two transitions: #354. The day
        they carry it this test passes without being expected to, and unittest says so: the
        decorator goes then, and the two saves join the table of the test before it."""
        for save in ("BIP-85 mnemonic", "BIP-85 WIF"):
            loop = unlocked()
            try:
                self.assertEqual(TO[save](loop)["title"], "Error!", save)
            finally:
                loop.close()

    def test_a_corrupt_image_shows_an_error_and_no_success(self):
        """A card with no boot sector: the card is there, and no save reaches it."""
        image = self.image()
        damaged = bytearray(image.read_bytes())
        damaged[:512] = bytes(512)  # the boot sector, gone
        image.write_bytes(damaged)
        before = image.read_bytes()
        first = True
        # the card is there: the check of the apps lets every save by, and each fails in the
        # mount. **What the assertions hold is the port's today, not the legacy:** the legacy
        # shows `Error!` for an error it did not expect, here too; the port shows `Unknown
        # error` until the flows of the spec carry it (#354)
        for save in ("wallet", "single key", "account", "BIP-85 mnemonic", "mnemonic"):
            loop = unlocked(f"--sd={image}")
            try:
                if first:
                    self.assertIs(loop.control("!status")["sd"], True, "the card is in the slot")
                    first = False
                shown = TO[save](loop)
                self.assertEqual(shown["title"], "Unknown error", save)
            finally:
                loop.close()
        self.assertEqual(image.read_bytes(), before, "nothing was written to the card")

    def test_an_image_with_no_room_shows_an_error_and_no_success(self):
        image = sdcard.make(self.here / "small.img", mib=1)
        # the card filled from the host until less than a cluster is free
        filler = self.here / "filler.bin"
        free = self.free_bytes(image)
        size = max(free - 200, 0)
        while size > 0:
            filler.write_bytes(b"f" * size)
            done = subprocess.run(["mcopy", "-i", str(image), str(filler), "::/filler.bin"], capture_output=True)
            if done.returncode == 0:
                break
            size -= 512
        self.assertLess(self.free_bytes(image), 512)
        loop = unlocked(f"--sd={image}")
        try:
            shown = TO["wallet"](loop)
            # the port's today: the legacy shows `Error!` (#354)
            self.assertEqual(shown["title"], "Unknown error")
        finally:
            loop.close()
        self.assertEqual([entry.name for entry in sdcard.list_(image)], ["filler.bin"])
        self.assertEqual(sdcard.fsck(image)[0], 0)

    @staticmethod
    def free_bytes(image: Path) -> int:
        said = subprocess.run(["mdir", "-i", str(image), "::/"], capture_output=True, text=True).stdout
        # "                         33 466 368 bytes free": the number is cut in groups of three
        return int("".join(said.strip().splitlines()[-1].split()[:-2]))

    def test_a_card_that_fails_between_the_question_and_the_write(self):
        image = self.image()
        sdcard.put(image, "Default.json", b"old")
        loop = unlocked(f"--sd={image}", "--sd-fail=1")
        try:
            prompt = TO["wallet"](loop)
            self.assertEqual(prompt["title"], "Overwrite?")
            shown = loop.click("Confirm")
            # the port's today: the legacy shows `Error!` (#354)
            self.assertEqual(shown["title"], "Unknown error")
        finally:
            loop.close()
        self.assertEqual(sdcard.cat(image, "Default.json"), b"old", "the old file is as it was")

    def test_the_second_save_asks_and_cancel_keeps_the_old_bytes(self):
        image = self.image()
        sdcard.put(image, "Default.json", b"old")
        loop = unlocked(f"--sd={image}")
        try:
            prompt = TO["wallet"](loop)
            self.assertEqual((prompt["title"], prompt["message"]),
                             ("Overwrite?", "File Default.json already exists on the SD card. Overwrite?"))
            self.assertEqual(sdcard.cat(image, "Default.json"), b"old", "nothing before the answer")
            loop.click("Cancel")
            self.assertEqual(sdcard.cat(image, "Default.json"), b"old", "Cancel keeps the old bytes")
            shown = loop.click("Save to SD card")
            self.assertEqual(shown["title"], "Overwrite?")
            alert = loop.click("Confirm")
            self.assertEqual(alert["title"], "Success!")
        finally:
            loop.close()
        if legacy_there():
            self.assertEqual(sdcard.cat(image, "Default.json"), legacy_files.files_of()["Default.json"])


if __name__ == "__main__":
    unittest.main()
