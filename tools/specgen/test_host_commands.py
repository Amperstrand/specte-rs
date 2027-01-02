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

import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "python"))

from specter_harness.spec import (  # noqa: E402
    NO_KEY_REFUSED, SpecModel, load_spec, python_int, read_derivation, read_verify_address,
)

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
        # src/apps/wallets/manager.py, parse_stream: `UR:BYTES/` or the base64 prefix of a PSBT.
        # The shape is read when the request has no first word: 20 bytes or more with no blank
        # in its 20 first bytes. Under 20 bytes with no blank the request is its own word
        # (get_prefix, src/app.py:32-43), and one no app has names nothing
        self.assertEqual(self.command(PSBT), "sign")
        self.assertEqual(self.command("UR:BYTES/1/of_x/LB/am"), "sign")
        self.assertEqual(self.command("UR:BYTES/1/of_x"), "import_mnemonic")
        self.assertEqual(self.command("UR:crypto-abc-0000000000"), "import_mnemonic")

    def test_a_descriptor_without_a_name_is_a_wallet_to_add(self):
        # parse_stream: `&`, `tr(`, `wsh(` or `sh(` in the first 40 bytes, and no `?` there
        self.assertEqual(self.command("wpkh(xyzabcdefgh)&name"), "addwallet")
        self.assertEqual(self.command("tr(xyzabcdefghi)#abc"), "addwallet")
        self.assertEqual(self.command("bc1qxy2kgdygjrsqtzq?x&y"), "import_mnemonic")
        self.assertEqual(self.command("wpkh(x)#abc"), "import_mnemonic")

    def test_an_address_is_verified(self):
        # parse_stream: the scheme of an address, or `index=` in the first 40 bytes
        self.assertEqual(self.command("bitcoin:bc1qxy2kgdygjr"), "verify_address")
        self.assertEqual(self.command("BITCOIN:BC1QXY2KGDYGJR"), "verify_address")
        self.assertEqual(self.command("bc1qxy2kgdygjrsqtzq2?index=3"), "verify_address")
        self.assertEqual(self.command("x" * 41 + "index=3"), "import_mnemonic")

    def test_a_first_word_that_is_no_command_names_nothing(self):
        # the first word is what the 20 first bytes hold before a blank, or the whole of a
        # request shorter than 20 bytes with no blank (`get_prefix`, src/app.py:32-43): when
        # no app has it, no app takes the request and no shape is read behind it
        # (`parse_stream` is called only when the prefix is None, src/apps/wallets/manager.py).
        # The request is tried as a mnemonic, as the legacy tries it (#506)
        for request in ("My wallet&wpkh(x)", "tr(x)#abc", "bc1q?x&y", "UR:BYTES/1/of_x", "cHNidP8BAAAAAAAA",
                        "bitcoin:bc1qxy", "BITCOIN:BC1Q", "name index=3", "foo sh(x)#abc",
                        "foo bitcoin:bc1qxy2kgdygjr?index=0", "foo " + PSBT):
            with self.subTest(request):
                self.assertEqual(self.command(request), "import_mnemonic")
        # the two rows the table detects by the payload are not said by their name
        self.assertEqual(self.command("import_mnemonic " + GOOD), "import_mnemonic")
        self.assertEqual(self.command("verify_address bitcoin:bc1qxy2kgdygjr?index=0"), "import_mnemonic")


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

    def test_a_request_too_short_is_answered_and_never_raised_on(self):
        # #559: a screen would read parts of a request that are not there. Each command of the
        # table by its word alone, on the device that holds the key: the line of the Rust model
        # for those it answers with one, read from its code (`message::read`,
        # rust/crypto/src/message.rs:123; `xpub`, rust/crypto/src/lib.rs:506; `checked`,
        # :713; `derived_address`, :600; `psbt_bytes`, rust/crypto/src/sign.rs:153), and a screen
        # for the others. `verify_address` is the word of no app of the legacy
        # (`door-routing-by-word`, #506) and `getrandom` alone is entropy, which the Rust model
        # makes and this model does not: the two are held to an answer only
        lines = {
            "signmessage": "error: Invalid data encoding",
            "xpub": 'error: Invalid path: ""',
            "addwallet": "error: Can't parse descriptor",
            "showaddr": "error: Too many arguments",
            "sign": "error: Invalid PSBT magic!",
        }
        words = [prefix for _, prefix in named(self.spec)]
        self.assertGreaterEqual(len(words), 12)
        for word in words:
            for stop in (False, True):
                with self.subTest(word=word, stop=stop):
                    self.model = on_the_main_menu(self.spec)
                    try:
                        out = self.model.act({"do": "host", "request": word, "stop_at_prompt": stop})
                    except Exception as exc:  # noqa: BLE001 - what this test forbids
                        self.fail(f"{word!r} raises {type(exc).__name__}: {exc}")
                    if word in lines:
                        self.assertIsNone(out["screen"])
                        self.assertEqual(self.model.host_result, lines[word])
                        self.assertEqual(self.model.state, "menu.main")
                        self.assertFalse(self.model.stack)
                    else:
                        self.assertTrue(out["screen"] is not None or self.model.host_result, "no screen, no answer")
        # the same lines, by what is left of the request where a screen would have read more of it
        for request, line in (("signmessage ", "error: Invalid data encoding"),
                              ("signmessage m/84h/1h/0h/0/0", "error: Invalid data encoding"),
                              ("xpub ", 'error: Invalid path: ""'),
                              ("xpub M", 'error: Invalid path: "M"'),
                              ("addwallet ", "error: Can't parse descriptor"),
                              ("showaddr wpkh", "error: Too many arguments"),
                              ("showaddr wpkh m/84h/1h/0h/0/0 x y", "error: Too many arguments"),
                              ("sign ", "error: Invalid PSBT magic!"),
                              ("sign psbt", "error: Invalid PSBT magic!")):
            with self.subTest(request):
                out = self.act(request)
                self.assertIsNone(out["screen"])
                self.assertEqual(self.model.host_result, line)
                self.assertEqual(self.model.state, "menu.main")

    def test_a_short_request_is_read_before_the_key_is_asked_for(self):
        # the review of #561: at the PIN entered and no key, the Rust model answers the line of
        # what it cannot read where it reads the request before it asks for the key:
        # `check_wallet` parses the descriptor before `owns` asks for the key
        # (rust/crypto/src/seam.rs:75-79; `checked`, rust/crypto/src/lib.rs:709-714),
        # `derived_address` counts the parts before :624 asks for it (lib.rs:596-601), and
        # `message::read` reads before the fingerprint. The legacy reads the request first as
        # well (src/apps/wallets/manager.py:254-255, :276-283), but has its host off there
        # (src/specter.py:243-247): nothing was measured
        for request, line in (("addwallet", "error: Can't parse descriptor"),
                              ("addwallet ", "error: Can't parse descriptor"),
                              ("showaddr", "error: Too many arguments"),
                              ("showaddr wpkh", "error: Too many arguments"),
                              ("showaddr wpkh m/84h/1h/0h/0/0 x y", "error: Too many arguments"),
                              ("signmessage", "error: Invalid data encoding"),
                              ("signmessage m/84h/1h/0h/0/0", "error: Invalid data encoding")):
            with self.subTest(request):
                self.model = SpecModel(self.spec, start="menu.init")
                out = self.model.act({"do": "host", "request": request})
                self.assertIsNone(out["screen"])
                self.assertEqual(self.model.host_result, line)
                self.assertEqual(self.model.state, "menu.init")
                self.assertFalse(self.model.stack)

    def test_a_path_the_port_refuses_as_it_reads_it_answers_the_bad_path_line(self):
        # the review of #561: a step beyond the range of an index, or a negative one, is refused
        # by the Rust wallet as it reads the path (`parse_item`, rust/wallet/src/path.rs:60-77),
        # and `xpub` answers its bad-path line (rust/crypto/src/lib.rs:502-506). The legacy
        # reads the step and fails where the key is derived, by an exception it does not know
        # (`xpub m/4294967296`: "error: Unknown error", measured on the oracle, fa39eb7,
        # 2026-12-26, on its simulator: "Index should be less than 2^32"), or answers a key
        # (`xpub m/-1`: "a key on the device, and a signature; the port refuses",
        # docs/research/experiments/2026-12-17-differential-fuzz/README.md:74; not measured by
        # the lane of #559): a divergence the ledger of the port accepts (entry 14,
        # rust/wallet/README.md; D16, docs/playbook/reasoning.md;
        # tools/differential/known_divergences.json, `path-negative-index`), and the model
        # follows the port
        for path in ("m/4294967296", "m/-1", "m/2147483648h", "m/0h/-2147483648", "m/1h2147483648"):
            with self.subTest(path):
                out = self.act(f"xpub {path}")
                self.assertIsNone(out["screen"])
                self.assertEqual(self.model.host_result, f'error: Invalid path: "{path}"')
                self.assertEqual(self.model.state, "menu.main")
        # the row of the command table has no line for the exception the legacy answers
        self.assertNotIn("unknown", self.spec["commands"]["xpub"]["errors"])

    def test_a_fingerprint_of_fewer_bytes_is_not_the_fingerprint_of_the_device(self):
        # the review of #561: the token is read as the first eight characters of it as hex, the
        # whole of it where it is shorter, so an even count of hex digits is a fingerprint and
        # fewer than four bytes are not the device's (rust/crypto/src/message.rs:131-136;
        # src/apps/signmessage/signmessage.py:47-49, where `unhexlify` of four characters
        # succeeds): `error: Not my fingerprint`, and on a device that holds no key the refusal
        # of the key. Read from the two sources; not measured on the oracle
        for token in ("abcd", "aaaaaa", "ABCDEF01/84h/1h/0h/0/0"):
            with self.subTest(token):
                out = self.act(f"signmessage {token} ascii:x")
                self.assertIsNone(out["screen"])
                self.assertEqual(self.model.host_result, "error: Not my fingerprint")
                self.assertEqual(self.model.state, "menu.main")
                self.assertFalse(self.model.stack)
        self.model = SpecModel(self.spec, start="menu.init")
        out = self.model.act({"do": "host", "request": "signmessage abcd ascii:x"})
        self.assertIsNone(out["screen"])
        self.assertEqual(self.model.host_result, "error: Device is locked")
        self.assertEqual(self.model.state, "menu.init")

    def test_the_parts_of_showaddr_are_refused_before_any_screen(self):
        # the review of #561: `derived_address` (rust/crypto/src/lib.rs:595-637) and `showaddr` of
        # the legacy (src/apps/wallets/manager.py:683-716) refuse, before any screen, what cannot
        # be read: for a script of several keys the redeem script, then the script type; otherwise
        # the count of the paths, then the path, behind a fingerprint that loses its eight
        # characters; then the key of the device, then the script type of the path, then the first
        # eight characters of a path behind a fingerprint, which must be hex (`owner_of`,
        # lib.rs:567-568; src/apps/wallets/manager.py:810-811). Measured on the oracle (fa39eb7,
        # 2026-12-26; `error: Unknown error` on its simulator, with the text of the exception):
        # two paths, `zzz/84h/1h/0h/0/0`, `wpkh` with a redeem script, `foo` with a path, and
        # `M/84h/1h/0h/0/0`; the rest by the two sources. The model holds no address, so where the
        # Rust model looks for the wallet that owns it, this model opens its screen
        path = "m/84h/1h/0h/0/0"
        before_the_key = (
            (f"showaddr wpkh {path},m", "error: Invalid number of paths, expected 1"),
            ("showaddr wpkh zzz/84h/1h/0h/0/0", "error: Unknown error"),
            ("showaddr wpkh m/zz/1h/0h/0/0", "error: Unknown error"),
            ("showaddr wpkh 73c5da0/84h/1h/0h/0/0", "error: Unknown error"),
            (f"showaddr foo {path} 00112233", "error: Unsupported script type: b'foo'"),
            (f"showaddr wpkh {path} 00112233", "error: Unsupported script type: b'wpkh'"),
            (f"showaddr wsh {path} zzz", "error: Unknown error"),
        )
        after_the_key = (
            (f"showaddr foo {path}", "error: Unsupported script type: b'foo'"),
            ("showaddr wpkh M/84h/1h/0h/0/0", "error: Unknown error"),
        )
        for start, loaded in (("menu.main", True), ("menu.init", False)):
            for request, line in before_the_key:
                with self.subTest(start=start, request=request):
                    self.model = SpecModel(self.spec, start=start, variables={"mnemonic_loaded": loaded})
                    out = self.model.act({"do": "host", "request": request, "confirm": "Close"})
                    self.assertIsNone(out["screen"])
                    self.assertEqual(self.model.host_result, line)
                    self.assertEqual(self.model.state, start)
        for request, line in after_the_key:
            with self.subTest(request=request):
                out = self.act(request)
                self.assertIsNone(out["screen"])
                self.assertEqual(self.model.host_result, line)
                self.assertEqual(self.model.state, "menu.main")
        # where the Rust model asks for the key, before the script type of the path, a device
        # that holds none answers the refusal of the key
        for request in (f"showaddr foo {path}", "showaddr wpkh M/84h/1h/0h/0/0"):
            with self.subTest(request=request):
                self.model = SpecModel(self.spec, start="menu.init")
                out = self.model.act({"do": "host", "request": request})
                self.assertIsNone(out["screen"])
                self.assertEqual(self.model.host_result, "error: Device is locked")
                self.assertEqual(self.model.state, "menu.init")

    def test_a_token_that_is_no_path_and_no_fingerprint_is_an_unknown_error(self):
        # #559: `unhexlify(path[:8])` of the legacy raises for a token that is neither a path
        # from `m` nor an even count of hex digits (src/apps/signmessage/signmessage.py:46-47),
        # before the keystore is asked for its fingerprint, and its USB host answers an exception
        # it does not know as "error: Unknown error" (src/hosts/usb.py:176-178; measured on the
        # oracle, fa39eb7, 2026-12-26). The Rust model reads it the same way (`message::read`,
        # rust/crypto/src/message.rs:118-151), on a device that holds a key and on one that holds
        # none; a path it cannot read is answered the same line
        for start, loaded in (("menu.main", True), ("menu.init", False)):
            for token in ("zzz/84h/1h/0h/0/0", "73c5da0/84h/1h/0h/0/0", "M/84h/1h/0h/0/0",
                          "zzzzzzzz/0/1", "m/zz/1h/0h/0/0"):
                with self.subTest(start=start, token=token):
                    self.model = SpecModel(self.spec, start=start, variables={"mnemonic_loaded": loaded})
                    out = self.model.act({"do": "host", "request": f"signmessage {token} ascii:x", "confirm": "Confirm"})
                    self.assertIsNone(out["screen"])
                    self.assertEqual(self.model.host_result, "error: Unknown error")
                    self.assertEqual(self.model.state, start)
        errors = self.spec["commands"]["signmessage"]["errors"]
        self.assertEqual(errors["malformed path"], "error: Unknown error")
        self.assertEqual(errors["short"], "error: Invalid data encoding")

    def test_an_address_is_verified_by_a_wallet_the_device_holds(self):
        # #559: the address and the index are read before a wallet is looked for
        # (`read_verify_address`, rust/model/src/crypto.rs:156-180; src/apps/wallets/manager.py:259-271,
        # measured on the oracle, fa39eb7, 2026-12-26), and where none owns the address the line
        # is answered without a screen (`find_wallet_from_address`, :801-824). A device with the
        # PIN entered and no key holds no wallet either: the same line there, as the Rust model
        # answers (`RealCrypto::verified_address`), where the legacy has its USB host off
        # (src/specter.py:243-247). The lines carry no name of the class of the error
        # (src/specter.py:716-719, src/hosts/usb.py:169-170)
        address = "bcrt1q6rz28mcfaxtmd6v789l9rrlrusdprr9pz3cppk"
        not_found = f"error: Can't find wallet owning address {address}"
        no_index = "error: Can't verify address with unknown index"
        before_any_wallet = (
            (f"bitcoin:{address}", no_index),
            (f"bitcoin:{address}?foo=1", no_index),
            ("index=0", no_index),
            (f"bitcoin:{address}?index=abc", "error: Unknown error"),
            (f"bitcoin:{address}?index=0?", "error: Unknown error"),
        )
        for start, loaded in (("menu.main", True), ("menu.init", False)):
            for request, line in before_any_wallet:
                with self.subTest(start=start, tail=request[-12:]):
                    self.model = SpecModel(self.spec, start=start, variables={"mnemonic_loaded": loaded})
                    out = self.model.act({"do": "host", "request": request, "confirm": "Close"})
                    self.assertIsNone(out["screen"])
                    self.assertEqual(self.model.host_result, line)
                    self.assertEqual(self.model.state, start)
        # no key, no wallet: the line of a wallet that is not found, with the address in it
        self.model = SpecModel(self.spec, start="menu.init")
        out = self.model.act({"do": "host", "request": f"bitcoin:{address}?index=0", "confirm": "Close"})
        self.assertIsNone(out["screen"])
        self.assertEqual(self.model.host_result, not_found)
        self.assertEqual(self.model.state, "menu.init")
        # the rows of the command table state the lines, without the name of the class
        errors = self.spec["commands"]["verify_address"]["errors"]
        self.assertEqual(errors, {"no index": no_index, "unknown": "error: Can't find wallet owning address <addr>",
                                  "malformed": "error: Unknown error",
                                  "no key": "error: Can't find wallet owning address <addr>",
                                  "index out of range": "error: Invalid index <index>"})
        # the review of #561: an index that is negative, or of the hardened range or more, is
        # refused with its number before any screen: the first wallet is asked for the address at
        # it, and `get_descriptor` refuses it (src/apps/wallets/wallet.py:154-155; measured on
        # the oracle, fa39eb7, 2026-12-26: `index=-1` answers "error: Invalid index -1"), as the
        # Rust model does (`verified_address`, rust/crypto/src/lib.rs:649-656; its test:
        # rust/crypto/src/tests/addresses.rs:328-345)
        for index in ("-1", "2147483648", "4294967296", "99999999999999999999"):
            with self.subTest(index):
                self.model = SpecModel(self.spec, start="menu.main", variables={"mnemonic_loaded": True, "wallets": ["Default"]})
                out = self.model.act({"do": "host", "request": f"bitcoin:{address}?index={index}", "confirm": "Close"})
                self.assertIsNone(out["screen"])
                self.assertEqual(self.model.host_result, f"error: Invalid index {int(index)}")
                self.assertEqual(self.model.state, "menu.main")
                self.assertFalse(self.model.stack)
        # with no wallet on the device none is asked: the line of a wallet that is not found
        self.model = SpecModel(self.spec, start="menu.init")
        out = self.model.act({"do": "host", "request": f"bitcoin:{address}?index=-1", "confirm": "Close"})
        self.assertIsNone(out["screen"])
        self.assertEqual(self.model.host_result, not_found)

    def test_a_request_for_an_address_opens_the_screen_of_the_wallet(self):
        # #559: `showaddr` and a request to verify an address open the screen of the address in
        # its wallet (`WalletScreen`, src/apps/wallets/screens.py:18-40; measured on the oracle,
        # fa39eb7, 2026-12-26: "Receiving address #0" for m/84h/1h/0h/0/0, "Change address #5"
        # for 73c5da0a/84h/1h/0h/1/5), and Close ends the request. The model holds no address
        # and cannot tell which wallet owns the one asked for, so every such request reaches the
        # screen and answers `success` on Close, as the Rust model does for its recorded wallet
        # (`answer_signed` of the Rust model, rust/model/src/host.rs:356-364)
        address = "bcrt1q6rz28mcfaxtmd6v789l9rrlrusdprr9pz3cppk"
        not_found = f"error: Can't find wallet owning address {address}"
        for request, place in (("showaddr wpkh m/84h/1h/0h/0/0", "Receiving address #0"),
                               ("showaddr wpkh 73c5da0a/84h/1h/0h/1/5", "Change address #5"),
                               (f"bitcoin:{address}?index=0", "Receiving address #0")):
            for stop in (False, True):
                with self.subTest(request, stop=stop):
                    # the device holds a wallet: without one, none can own the address
                    self.model = SpecModel(self.spec, start="menu.main", variables={"mnemonic_loaded": True, "wallets": ["Default"]})
                    out = self.model.act({"do": "host", "request": request, "confirm": "Close", "stop_at_prompt": stop})
                    # the snapshot is the one of the screen as it opened, on the two ways
                    self.assertEqual((out["state"], out["note"], out["popup"]), ("wallet.address", place, True))
                    if stop:
                        self.assertIsNone(self.model.host_result)
                        self.assertEqual(self.model.state, "wallet.address")
                        self.model.act({"do": "click", "label": "Close"})
                    self.assertEqual(self.model.host_result, "success")
                    self.assertEqual(self.model.state, "menu.main")
                    self.assertFalse(self.model.stack)
        # the label of a button the screen does not show leaves the request waiting on the screen
        model = SpecModel(self.spec, start="menu.main", variables={"mnemonic_loaded": True, "wallets": ["Default"]})
        out = model.act({"do": "host", "request": "showaddr wpkh m/84h/1h/0h/0/0", "confirm": "Confirm"})
        self.assertEqual(out["state"], "wallet.address")
        self.assertIsNone(model.host_result)
        self.assertTrue(model.in_host_request)
        # no wallet on the device: none can own the address, answered without a screen
        # (`verified_address` of the Rust model, with no wallet to look through)
        out = self.act(f"bitcoin:{address}?index=0")
        self.assertIsNone(out["screen"])
        self.assertEqual(self.model.host_result, not_found)

    def test_the_prompt_of_the_blinding_key_opens_where_the_device_is_unlocked(self):
        # #559: the blinding-keys app of the legacy asks before it answers
        # (src/apps/blindingkeys/app.py:43-49), and refuses before any screen only while its
        # keystore is locked (:39-40); measured on the oracle (fa39eb7, 2026-12-26): the prompt
        # "Confirm the action", a WIF of 52 characters on Confirm, "error: User cancelled" on Cancel
        for stop in (False, True):
            for label, expected in (("Confirm", "a wif"), ("Cancel", "error: User cancelled")):
                with self.subTest(stop=stop, label=label):
                    self.model = on_the_main_menu(self.spec)
                    out = self.model.act({"do": "host", "request": "slip77", "confirm": label, "stop_at_prompt": stop})
                    self.assertEqual((out["screen"], out["title"]), ("Prompt", "Confirm the action"))
                    if stop:
                        self.assertEqual(self.model.state, "prompt.slip77")
                        self.assertIsNone(self.model.host_result)
                        self.model.act({"do": "click", "label": label})
                    answer = self.model.host_result
                    if expected == "a wif":
                        self.assertTrue(re.fullmatch(r"[1-9A-HJ-NP-Za-km-z]{51}L", answer), answer)
                    else:
                        self.assertEqual(answer, expected)
                    self.assertEqual(self.model.state, "menu.main")
                    self.assertFalse(self.model.stack)

    def test_the_lines_of_the_command_table_carry_no_name_of_the_class_of_the_error(self):
        # #559: the legacy raises the errors of its wallets app again as `HostError` of their
        # message (src/specter.py:716-719), and its USB host answers "error: " and the message
        # alone (src/hosts/usb.py:169-170); measured on the oracle (fa39eb7, 2026-12-26)
        table = self.spec["commands"]
        for cmd_id, key, line in (
            ("addwallet", "duplicate", "error: Wallet with this descriptor already exists"),
            ("addwallet", "network", "error: Some keys don't belong to the <network> network!"),
            ("addwallet", "parse", "error: Can't parse descriptor"),
            ("sign", "magic", "error: Invalid PSBT magic!"),
            ("sign", "no sigs", "error: We didn't add any signatures!\n\nMaybe you forgot to import the wallet?\n\n"
                                "Scan the wallet descriptor to import it."),
            ("verify_address", "no index", "error: Can't verify address with unknown index"),
            ("verify_address", "unknown", "error: Can't find wallet owning address <addr>"),
            ("showaddr", "arguments", "error: Too many arguments"),
        ):
            with self.subTest(cmd_id=cmd_id, key=key):
                self.assertEqual(table[cmd_id]["errors"][key], line)
        for cmd_id in ("addwallet", "sign", "verify_address"):
            for key, line in table[cmd_id]["errors"].items():
                self.assertFalse(line.startswith("error: Wallet error:"), (cmd_id, key, line))
            self.assertNotIn("Wallet error:", table[cmd_id]["response"])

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


class HowTheRequestIsRead(unittest.TestCase):
    """The three readers the Rust model has, as the spec model ports them (#559)."""

    def test_a_derivation_path_is_read_as_the_steps_of_the_legacy(self):
        # `path::parse`, rust/wallet/src/path.rs:51-77: `m`, the steps in decimal, `h`, `H` or `'`
        # for a hardened one, a trailing `/` ignored, a path that does not begin with `m` read
        # all the same (measured on the oracle, 2026-12-26: `xpub 0` answers the key of m/0)
        self.assertEqual(read_derivation("m"), [])
        self.assertEqual(read_derivation("m/"), [])
        self.assertEqual(read_derivation("m/84h/1h/0h"), [0x80000054, 0x80000001, 0x80000000])
        self.assertEqual(read_derivation("m/84H/1'/0"), [0x80000054, 0x80000001, 0])
        self.assertEqual(read_derivation("0"), [0])
        self.assertEqual(read_derivation("m/ 1 /2"), [1, 2])
        # no path: the line of a bad path
        for path in ("", "M", "zzz", "m//1", "m/1h2", "m/0x1", "m/1_0", "m/h"):
            with self.subTest(path):
                with self.assertRaises(ValueError):
                    read_derivation(path)
        # a step beyond the range of an index, or a negative one, is what the Rust wallet refuses
        # as it reads it (`Error::HDError`, path.rs:72-76), and `xpub` answers its bad-path line
        # for. The legacy reads the step: `m/4294967296` fails where the key is derived, and the
        # device answers "error: Unknown error" (measured on the oracle, fa39eb7, 2026-12-26, on
        # its simulator: "Index should be less than 2^32"), and `-1` answers a key on the device
        # (docs/research/experiments/2026-12-17-differential-fuzz/README.md:74, "a key on the
        # device, and a signature; the port refuses"; the ledger of the port, entry 14,
        # rust/wallet/README.md): the lane of #559 measured no `xpub m/-1`
        for path in ("-1", "m/2147483648h", "m/4294967296"):
            with self.subTest(path):
                with self.assertRaises(OverflowError):
                    read_derivation(path)

    def test_an_index_is_read_as_micropython_reads_an_integer(self):
        # `python_int`, rust/model/src/crypto.rs:233-255: the blanks of ASCII, a sign, digits,
        # the blanks again; no underscore and no prefix of a base
        self.assertEqual([python_int(text) for text in ("5", " 12 ", "+7", "-3", "007", "0")], [5, 12, 7, -3, 7, 0])
        for text in ("", " ", "0x5", "1_0", "1h", "abc", "--1", "1 2"):
            with self.subTest(text):
                with self.assertRaises(ValueError):
                    python_int(text)

    def test_an_address_and_its_index_are_read_before_a_wallet_is_looked_for(self):
        # `read_verify_address`, rust/model/src/crypto.rs:156-180; src/apps/wallets/manager.py:259-271
        self.assertEqual(read_verify_address("bitcoin:A?index=0"), ("A", 0))
        self.assertEqual(read_verify_address("BITCOIN:A?foo=1&index=5"), ("A", 5))
        self.assertEqual(read_verify_address("A?index=1&index=0"), ("A", 1))
        self.assertEqual(read_verify_address("bitcoin:bitcoin:A?index=+1"), ("A", 1))
        self.assertEqual(read_verify_address("bitcoin:bitcoin:A?index= 1 "), ("A", 1))
        self.assertEqual(read_verify_address("A?index=1&index=0"), ("A", 1))
        # a query that carries no `index=` names none, where the address part does carry the text
        self.assertEqual(read_verify_address("index=0?foo=1"), ("index=0", None))
        for request in ("A", "A?foo=1", "index=0"):
            with self.subTest(request):
                with self.assertRaises(LookupError):
                    read_verify_address(request)
        for request in ("A?index=abc", "A?index=0?", "A?index=0x5"):
            with self.subTest(request):
                with self.assertRaises(ValueError):
                    read_verify_address(request)


if __name__ == "__main__":
    unittest.main(verbosity=2)
