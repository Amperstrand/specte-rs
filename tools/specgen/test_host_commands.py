#!/usr/bin/env python3
"""Known-answer tests for how the spec model names a request of the host.

  .venv/bin/python tools/specgen/test_host_commands.py

Every row states what the legacy does with a request, with the line of its source
that says so, and checks that the spec model does the same. The rows are read from
the command table itself where the table carries the fact (the prefix of a
command), so that a row added to the table is judged by the same rule.

The legacy: `process_host_request` asks every app whether it takes the request
(src/specter.py); each app that works by name compares the first word of the
request, cut at the space, with its name; the wallets app reads a request without
a name by its payload (`parse_stream`); what no app takes is tried as a mnemonic
(`maybe_import_mnemonic`), and a text that is no mnemonic raises, which the loop
answers with "Can't find matching app for this request". A command the table gives to
the calls between apps only (`set_mnemonic`) is the request of no app.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "python"))

from specter_harness.spec import NO_KEY_REFUSED, SpecModel, load_spec  # noqa: E402

GOOD = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about"
WRONG_CHECKSUM = "abandon " * 11 + "abandon"
REFUSAL = "error: Can't find matching app for this request:\n\n %r"
PSBT = "cHNidP8B" + "A" * 40
NO_KEY_LINE = "error: Device is locked"


def on_the_main_menu(spec):
    """A device on the main menu. Every way to that menu loads a key (spec/flows), so the model
    started there is told the key is loaded: asked without one, it answers a device that holds
    none (`NO_KEY_REFUSED`)."""
    return SpecModel(spec, start="menu.main", variables={"mnemonic_loaded": True})


def cross_app_only(spec):
    """The commands the table gives to the calls between apps only: the request of no app."""
    return [cid for cid, c in spec["commands"].items() if "cross-app only" in str(c.get("app", ""))]


def named(spec):
    """The commands whose row gives a prefix: what the request says to reach them."""
    return [(cid, c["prefix"]) for cid, c in spec["commands"].items()
            if c.get("prefix") and not c["prefix"].startswith("(") and cid not in cross_app_only(spec)]


class TheNameOfARequest(unittest.TestCase):
    def setUp(self):
        self.spec = load_spec()

    def command(self, request):
        return SpecModel(self.spec, start="menu.main")._host_command(request)

    def test_a_command_is_said_by_the_prefix_its_row_gives(self):
        # every app that works by name: `if prefix == b"<name>"`, and the backup app: `bip39:`
        rows = named(self.spec)
        self.assertGreaterEqual(len(rows), 12)
        for cmd_id, prefix in rows:
            with self.subTest(cmd_id):
                self.assertEqual(self.command(prefix + " x"), cmd_id)
                self.assertEqual(self.command(prefix), cmd_id)

    def test_the_backup_app_knows_bip39_and_a_phrase_not_the_word_backup(self):
        # src/apps/backup.py: `data.startswith(b"bip39:")`; the word `backup` is the request of no app
        self.assertEqual(self.command("bip39: " + GOOD), "backup")
        self.assertEqual(self.command("backup"), "import_mnemonic")
        self.assertEqual(self.command("backup " + GOOD), "import_mnemonic")

    def test_the_first_word_is_compared_whole(self):
        # `prefix == b"addwallet"`: a longer word is no command
        self.assertEqual(self.command("addwalletXYZ"), "import_mnemonic")
        self.assertEqual(self.command("signmessage hello"), "signmessage")

    def test_a_command_of_the_calls_between_apps_is_not_a_request_of_the_host(self):
        # the table says of `set_mnemonic`: (root, cross-app only). No app of the legacy has the
        # prefix (the `prefixes` of src/apps/*); the command lives in `cross_app_communicate`
        # (src/specter.py:224-237), where an app asks the root
        self.assertEqual(cross_app_only(self.spec), ["set_mnemonic"])
        self.assertEqual(self.command("set_mnemonic " + GOOD), "import_mnemonic")
        self.assertEqual(self.command("set_mnemonic"), "import_mnemonic")

    def test_a_psbt_without_a_name_is_a_signing_request(self):
        # src/apps/wallets/manager.py, parse_stream: `UR:BYTES/` or the base64 prefix of a PSBT
        self.assertEqual(self.command(PSBT), "sign")
        self.assertEqual(self.command("UR:BYTES/1/of_x"), "sign")
        self.assertEqual(self.command("UR:crypto-abc"), "import_mnemonic")

    def test_a_descriptor_without_a_name_is_a_wallet_to_add(self):
        # parse_stream: `&`, `tr(`, `wsh(` or `sh(` in the first 40 bytes, and no `?` there
        self.assertEqual(self.command("My wallet&wpkh(x)"), "addwallet")
        self.assertEqual(self.command("tr(x)#abc"), "addwallet")
        self.assertEqual(self.command("bc1q?x&y"), "import_mnemonic")
        self.assertEqual(self.command("wpkh(x)#abc"), "import_mnemonic")

    def test_an_address_is_verified(self):
        # parse_stream: the scheme of an address, or `index=` in the first 40 bytes
        self.assertEqual(self.command("bitcoin:bc1qxy"), "verify_address")
        self.assertEqual(self.command("BITCOIN:BC1Q"), "verify_address")
        self.assertEqual(self.command("name index=3"), "verify_address")
        self.assertEqual(self.command("x" * 41 + "index=3"), "import_mnemonic")


class WhatTheModelAnswers(unittest.TestCase):
    def setUp(self):
        self.spec = load_spec()

    def act(self, request):
        self.model = on_the_main_menu(self.spec)
        return self.model.act({"do": "host", "request": request})

    def test_a_request_no_app_knows_is_refused_and_no_screen_opens(self):
        # src/specter.py, process_host_request: HostError with what is left of the request
        # after `maybe_import_mnemonic` read its first 240 bytes (src/specter.py:653, :707)
        for request in ("backup", WRONG_CHECKSUM, "backup " + GOOD, "wpkh(x)#abc", "set_mnemonic", "set_mnemonic " + GOOD):
            with self.subTest(request[:20]):
                out = self.act(request)
                self.assertIsNone(out["screen"])
                self.assertEqual(self.model.host_result, REFUSAL % request.encode()[240:340])
                self.assertEqual(self.model.state, "menu.main")
                self.assertFalse(self.model.stack)

    def test_a_mnemonic_opens_the_import_prompt(self):
        # maybe_import_mnemonic: MnemonicPrompt "Imported mnemonic:"
        out = self.act(GOOD)
        self.assertEqual(out["screen"], "MnemonicPrompt")
        self.assertEqual(out["title"], "Imported mnemonic:")

    def test_a_phrase_with_bip39_opens_the_backup_prompt(self):
        # src/apps/backup.py:26-29: a Prompt ("Load this mnemonic to memory?", "Mnemonic:")
        # with a MnemonicTable under its message; the class is Prompt, not MnemonicPrompt,
        # which is the screen of an import (src/gui/screens/mnemonic.py:27)
        out = self.act("bip39: " + GOOD)
        self.assertEqual((out["screen"], out["template"]), ("Prompt", "prompt"))
        self.assertEqual((out["title"], out["message"]), ("Load this mnemonic to memory?", "Mnemonic:"))

    def test_words_that_make_no_key_are_refused_before_any_screen(self):
        # src/apps/backup.py:23-25: the app judges the words before it makes a screen, and
        # src/hosts/usb.py:169-170 answers "error: " and the message of the error alone
        for words in ("zebra", "", WRONG_CHECKSUM):
            with self.subTest(words[:12]):
                out = self.act("bip39: " + words)
                self.assertIsNone(out["screen"])
                self.assertEqual(self.model.host_result, "error: Invalid mnemonic!")
                self.assertEqual(self.model.state, "menu.main")
                self.assertFalse(self.model.stack)

    def test_a_label_that_is_nothing_is_refused_before_any_screen(self):
        # src/apps/label.py:33-35: the app reads the label after the prefix, strips it, and
        # refuses one that is nothing before it makes a screen; src/hosts/usb.py:169-170
        # answers "error: " and the message of the error alone. A request of the word alone
        # is left at its end by `get_prefix` (src/app.py): there is no label to read
        label_before = SpecModel(self.spec, start="menu.main").vars.get("label")
        for request in ("setlabel", "setlabel ", "setlabel    "):
            with self.subTest(repr(request)):
                out = self.act(request)
                self.assertIsNone(out["screen"])
                self.assertEqual(self.model.host_result, "error: Device label cannot be empty")
                self.assertEqual(self.model.state, "menu.main")
                self.assertFalse(self.model.stack)
                self.assertEqual(self.model.vars.get("label"), label_before)

    def test_a_count_of_bytes_the_app_refuses_is_refused_before_any_screen(self):
        # src/apps/getrandom.py:31-40: a count that is no number leaves the default of 32 bytes;
        # one that is negative, or over 1000, raises before anything is shown, and the line of a
        # negative count carries the count; src/hosts/usb.py:169-170 answers "error: " and the
        # message of the error alone
        for request, line in (("getrandom -1", "error: Seriously? -1 bytes? No..."),
                              ("getrandom -5", "error: Seriously? -5 bytes? No..."),
                              ("getrandom 1001", "error: Sorry, 1k bytes max.")):
            with self.subTest(request):
                out = self.act(request)
                self.assertIsNone(out["screen"])
                self.assertEqual(self.model.host_result, line)
                self.assertEqual(self.model.state, "menu.main")
                self.assertFalse(self.model.stack)
        # the row of the command says the same lines, for the count each is written for
        errors = self.spec["commands"]["getrandom"]["errors"]
        self.assertEqual(errors["negative"], "error: Seriously? -1 bytes? No...")
        self.assertEqual(errors["too many"], "error: Sorry, 1k bytes max.")
        # what the app does not refuse is not refused by the model: no count, a count in range,
        # a count that is no number
        for request in ("getrandom", "getrandom 32", "getrandom 1000", "getrandom 0", "getrandom abc"):
            with self.subTest(request):
                self.act(request)
                self.assertFalse((self.model.host_result or "").startswith("error:"))

    def test_a_message_request_the_app_refuses_is_refused_before_any_screen(self):
        # the app judges the request on a device that holds the key (the fixture of `act`)
        refused = (
            ("signmessage 00000000/84h/1h/0h/0/0 ascii:hello specter", "error: Not my fingerprint"),
            ("signmessage 00000000/84h/1h/0h/0/0 hello specter", "error: Not my fingerprint"),
            ("signmessage m/84h/1h/0h/0/0 hello specter", "error: Invalid message encoding!"),
            ("signmessage 73c5da0a/84h/1h/0h/0/0 hello specter", "error: Invalid message encoding!"),
        )
        for request, line in refused:
            for stop in (False, True):
                with self.subTest(request=request, stop=stop):
                    self.model = on_the_main_menu(self.spec)
                    out = self.model.act({"do": "host", "request": request, "stop_at_prompt": stop})
                    self.assertIsNone(out["screen"])
                    self.assertEqual(self.model.host_result, line)
                    self.assertEqual(self.model.state, "menu.main")
                    self.assertFalse(self.model.stack)
        errors = self.spec["commands"]["signmessage"]["errors"]
        self.assertEqual(errors["fingerprint"], "error: Not my fingerprint")
        self.assertEqual(errors["encoding"], "error: Invalid message encoding!")
        accepted = (
            "signmessage m/84h/1h/0h/0/0 ascii:hello specter",
            "signmessage m/84h/1h/0h/0/0 base64:aGVsbG8=",
            "signmessage 73c5da0a/84h/1h/0h/0/0 ascii:hello specter",
        )
        for request in accepted:
            with self.subTest(request):
                out = self.act(request)
                self.assertEqual(out["screen"], "Prompt")
                self.assertFalse((self.model.host_result or "").startswith("error:"))

    def test_a_device_that_holds_no_key_answers_nothing_that_needs_one(self):
        # the PIN entered, the host heard, no key in RAM (the init menu): the port answers its
        # own line to a request that needs a key, before any screen, as the wallet of the Rust
        # model refuses when it is asked for the key (#507, #553). The legacy has no line of the
        # kind there: its USB host is off in that menu (src/specter.py:243-247)
        for request in ("fingerprint", "xpub m/44h/1h/0h", "addwallet Imported&wpkh([73c5da0a/44h/1h/0h]tpub/0/*)",
                        PSBT, "showaddr wpkh m/84h/1h/0h/0/0", "slip77",
                        "signmessage 73c5da0a/84h/1h/0h/0/0 ascii:hello specter"):
            with self.subTest(request[:24]):
                self.model = SpecModel(self.spec, start="menu.init")
                out = self.model.act({"do": "host", "request": request})
                self.assertIsNone(out["screen"])
                self.assertEqual(self.model.host_result, NO_KEY_LINE)
                self.assertEqual(self.model.state, "menu.init")
                self.assertFalse(self.model.stack)
        # the rows of the command table state the line, one for each command the model refuses
        for cmd_id in NO_KEY_REFUSED:
            with self.subTest(cmd_id):
                self.assertEqual(self.spec["commands"][cmd_id]["errors"]["no key"], NO_KEY_LINE)
        # `signmessage` for a path that begins with `m` is the one that reaches its screen: the
        # device needs no key to show the request; the wallet is asked for the signature when the
        # user takes it on, and refuses; one who backs out is answered as a user who did
        request = "signmessage m/84h/1h/0h/0/0 ascii:hello specter"
        for confirm, line in (("Confirm", NO_KEY_LINE), ("Cancel", "error: User cancelled")):
            with self.subTest(confirm):
                self.model = SpecModel(self.spec, start="menu.init")
                out = self.model.act({"do": "host", "request": request, "confirm": confirm})
                self.assertEqual(out["screen"], "Prompt")
                self.assertEqual(self.model.host_result, line)
                self.assertEqual(self.model.state, "menu.init")
                self.assertFalse(self.model.stack)

    def test_the_refusal_shows_what_follows_the_first_240_bytes_of_the_request(self):
        # `stream.read(240)` of the door of the mnemonic, then `stream.read(100)` of the
        # refusal (src/specter.py:653, :707): a request of 240 bytes or fewer leaves
        # nothing, a longer one its next hundred bytes; the cut is at a byte
        for request, left in (("x" * 150, b""), ("x" * 240, b""),
                              ("x" * 240 + "y" * 150, b"y" * 100),
                              ("x" * 239 + "ézzzzz", b"\xa9zzzzz")):
            with self.subTest(len(request)):
                self.act(request)
                self.assertEqual(self.model.host_result, REFUSAL % left)


if __name__ == "__main__":
    unittest.main(verbosity=2)
