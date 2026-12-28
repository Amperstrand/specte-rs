#!/usr/bin/env python3
"""The tests of `orchestrator.py`, the differential run of the port against the legacy.

    .venv/bin/python tools/differential/test_orchestrator.py -v

The verdicts, the ledger, the tags, the cases and the multiplication of the curve are tried
on answers made here, without the driver and without the oracle. The tests that run the two
of them on real cases are in `test_orchestrator_run.py`. The gate runs both files (the list
`tools_tests` of `tools/gate.sh`).
"""

from __future__ import annotations

import hashlib
import json
import random
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import doors  # noqa: E402
import orchestrator  # noqa: E402

WORDS = orchestrator.TEST_WORDS
VERDICTS = {
    "parity", "class-mismatch", "value-mismatch", "port-refuses", "legacy-refuses", "line-mismatch",
    "screen-mismatch", "refusal-text", "port-panic", "port-crashed", "legacy-crashed", "out-of-domain",
    "driver-gap", "oracle-gap", "unreachable-input",
}
TAGS = {
    "path:radix", "path:underscore", "path:vtab", "path:negative", "path:range", "path:garbage",
    "msg:base64", "desc:taproot", "name:none", "name:empty", "name:ampersand", "name:blanks",
    "name:non-ascii", "qr:empty", "mnemonic:blanks", "addr:owned", "addr:unowned",
    "addr:redeem", "addr:multi", "index:radix", "index:invalid",
    "key:none", "key:before", "door:text", "door:digital", "door:binary", "door:other-form", "door:app",
    "door:shaped", "door:worded", "door:blank-ascii", "door:blank-other", "door:words-valid",
    "door:words-invalid",
}
REFUSED_ECHO = "error: Can't find matching app for this request:\n\n b'"


def refused(cls):
    return {"error": cls, "message": cls}


def line(text):
    return {"line": text}


class TheVerdicts(unittest.TestCase):
    """What two answers come to, kind by kind."""

    def test_parity_is_the_same_answer(self):
        self.assertEqual(orchestrator.verdict_of("path_parse", {"steps": [1]}, {"steps": [1]}, False), "parity")
        self.assertEqual(orchestrator.verdict_of("path_parse", refused("ValueError"), refused("ValueError"), False), "parity")
        self.assertEqual(orchestrator.verdict_of("host_xpub", line("xpub6"), line("xpub6"), False), "parity")

    def test_the_library_kinds_compare_the_class_of_a_refusal(self):
        self.assertEqual(orchestrator.verdict_of("path_parse", refused("HDError"), refused("ValueError"), False), "class-mismatch")
        self.assertEqual(orchestrator.verdict_of("path_parse", refused("HDError"), refused("ValueError"), True), "parity")
        self.assertEqual(orchestrator.verdict_of("path_parse", refused("ValueError"), {"steps": [1]}, False), "port-refuses")
        self.assertEqual(orchestrator.verdict_of("path_parse", {"steps": [1]}, refused("ValueError"), False), "legacy-refuses")
        self.assertEqual(orchestrator.verdict_of("path_parse", {"steps": [1]}, {"steps": [2]}, False), "value-mismatch")

    def test_the_qr_encoders_carry_no_class(self):
        self.assertEqual(orchestrator.verdict_of("qr_bcur_parts", refused("EmptyPayload"), refused("ZeroDivisionError"), False), "parity")

    def test_a_host_line_is_compared_whole(self):
        self.assertEqual(orchestrator.verdict_of("host_xpub", line("error: Invalid path: \"m\""), line("xpub6"), False), "line-mismatch")
        self.assertEqual(
            orchestrator.verdict_of("host_xpub", line("error: Invalid path: \"m\""), line("error: Unknown error"), False), "refusal-text")
        self.assertEqual(
            orchestrator.verdict_of("host_xpub", line("error: Invalid path: \"m\""), line("error: Unknown error"), True), "parity")

    def test_addwallet_compares_two_lines(self):
        same = {"addwallet": "success", "listwallets": '["Default", "a"]'}
        other = {"addwallet": "success", "listwallets": '["Default", "b"]'}
        self.assertEqual(orchestrator.verdict_of("host_addwallet", same, dict(same), False), "parity")
        self.assertEqual(orchestrator.verdict_of("host_addwallet", same, other, False), "line-mismatch")

    def test_the_address_commands_compare_the_line_the_host_reads(self):
        port = {"addwallet": "success", "line": "bc1qcr8te4kr609gcawutmrza0j4xv80jy8z306fyu"}
        # what became of the wallet added before is said, not compared
        self.assertEqual(orchestrator.verdict_of("host_showaddr", port, dict(port, addwallet="error: x"), False), "parity")
        self.assertEqual(orchestrator.verdict_of("host_verify_address", port, dict(port, line="success"), False), "line-mismatch")
        both = {"addwallet": "none", "line": "error: Unknown error"}
        self.assertEqual(orchestrator.verdict_of("host_verify_address", dict(both, line="error: Unknown error x"), both, False), "refusal-text")

    def test_a_door_of_a_mnemonic_compares_its_screen_its_words_the_line_and_the_key(self):
        def door(screen, words, line, after):
            return {"screen": screen, "words": words, "line": line, "after": after, "after_asked": after}
        # the legacy names the screen by its class: the pair of the state of the model
        port = door("mnemonic.imported", WORDS, "success", "73c5da0a")
        device = door("MnemonicPrompt", WORDS, "success", "73c5da0a")
        self.assertEqual(orchestrator.verdict_of("host_import_mnemonic", port, device, False), "parity")
        self.assertEqual(orchestrator.verdict_of("host_import_mnemonic", dict(port, screen="Prompt"), dict(device, screen="Prompt"), False), "screen-mismatch")
        self.assertEqual(orchestrator.verdict_of("host_import_mnemonic", port, dict(device, words="zoo"), False), "screen-mismatch")
        # the model refuses where the device asks to confirm a mnemonic
        refused = door("", "", REFUSED_ECHO + "abandon'", "none")
        self.assertEqual(orchestrator.verdict_of("host_import_mnemonic", refused, device, False), "screen-mismatch")
        # the device loses the answer of a confirmed import (#150), and the key is compared
        self.assertEqual(orchestrator.verdict_of("host_import_mnemonic", port, dict(device, line="error: User cancelled"), False), "line-mismatch")
        self.assertEqual(orchestrator.verdict_of("host_import_mnemonic", port, dict(device, after="fdf9d4e6"), False), "line-mismatch")
        both = dict(refused, line=REFUSED_ECHO + "'")
        self.assertEqual(orchestrator.verdict_of("host_backup", refused, both, False), "refusal-text")
        self.assertEqual(orchestrator.verdict_of("host_backup", refused, both, True), "parity")
        # a screen read alike, another line: one side answers, the other refuses
        self.assertEqual(orchestrator.verdict_of("host_backup", dict(port, screen="prompt.backup"),
                                                  dict(port, screen="Prompt", line="error: Invalid mnemonic!"), False), "line-mismatch")

    def test_what_cannot_be_asked(self):
        gone = {"unreachable": "no key"}
        self.assertEqual(orchestrator.verdict_of("host_xpub", gone, gone, False), "unreachable-input")
        self.assertEqual(orchestrator.verdict_of("host_xpub", gone, line("xpub6"), False), "driver-gap")
        self.assertEqual(orchestrator.verdict_of("host_xpub", line("xpub6"), gone, False), "oracle-gap")
        self.assertEqual(
            orchestrator.verdict_of("aead_encrypt", {"out_of_domain": "the key is not 32 bytes"}, {"data": "00"}, False),
            "out-of-domain")
        self.assertEqual(orchestrator.verdict_of("path_parse", {"panic": "boom"}, {"steps": [1]}, False), "port-panic")
        self.assertEqual(orchestrator.verdict_of("path_parse", {"crashed": "segfault"}, {"steps": [1]}, False), "port-crashed")
        self.assertEqual(orchestrator.verdict_of("path_parse", {"steps": [1]}, {"crashed": "segfault"}, False), "legacy-crashed")

    def test_every_verdict_is_named_in_the_docstring_of_the_tool(self):
        for name in VERDICTS:
            self.assertIn("`%s`" % name, orchestrator.__doc__, name)


class TheLedger(unittest.TestCase):
    """An entry claims a divergence by its kind, its verdict, its answers and its tags."""

    ENTRY = {
        "id": "the-entry", "state": "open", "reference": "#1",
        "kinds": ["path_parse", "host_xpub"],
        "when": {"verdict": ["port-refuses", "line-mismatch"], "tag": "path:radix"},
    }

    def claim(self, entry, kind, case, port, legacy):
        return orchestrator.compare(kind, case, port, legacy, False, [entry])

    def test_a_claimed_divergence_is_known_and_keeps_its_verdict(self):
        case = {"cmd": "path_parse", "path": "m/0x10"}
        verdict, entry = self.claim(self.ENTRY, "path_parse", case, refused("ValueError"), {"steps": [16]})
        self.assertEqual((verdict, entry["id"]), ("port-refuses", "the-entry"))

    def test_another_verdict_another_kind_or_no_tag_is_not_claimed(self):
        entry = self.ENTRY
        self.assertEqual(self.claim(entry, "path_parse", {"cmd": "path_parse", "path": "m/16"}, refused("ValueError"), {"steps": [16]}), ("port-refuses", None))
        self.assertEqual(self.claim(entry, "slip132", {"cmd": "slip132", "path": "m/0x10"}, refused("ValueError"), {"version": "00"}), ("port-refuses", None))
        self.assertEqual(self.claim(entry, "path_parse", {"cmd": "path_parse", "path": "m/0x10"}, {"steps": [16]}, refused("ValueError")), ("legacy-refuses", None))

    def test_the_first_entry_that_matches_wins(self):
        second = {"id": "the-second", "state": "accepted", "reference": "DIV.x", "kinds": ["*"], "when": {"verdict": ["port-refuses"]}}
        verdict, entry = orchestrator.compare("path_parse", {"cmd": "path_parse", "path": "m/0x10"}, refused("ValueError"), {"steps": [16]},
                                              False, [self.ENTRY, second])
        self.assertEqual(entry["id"], "the-entry")
        verdict, entry = orchestrator.compare("seed", {"cmd": "seed", "words": "x"}, refused("KeyStoreError"), {"seed": "00"}, False,
                                              [self.ENTRY, second])
        self.assertEqual(entry["id"], "the-second")

    def test_parity_and_an_input_neither_side_takes_are_never_claimed(self):
        self.assertEqual(self.claim(self.ENTRY, "path_parse", {"cmd": "path_parse", "path": "m/0x10"}, {"steps": [16]}, {"steps": [16]}), ("parity", None))
        gone = {"unreachable": "no key"}
        self.assertEqual(self.claim(self.ENTRY, "path_parse", {"cmd": "path_parse", "path": "m/0x10"}, gone, gone), ("unreachable-input", None))

    def test_the_conditions_on_the_answers(self):
        entry = {"id": "e", "state": "open", "reference": "", "kinds": ["host_addwallet"],
                 "when": {"verdict": ["refusal-text"], "port_addwallet_prefix": "error: Can't parse descriptor",
                          "legacy_addwallet_prefix": "error: Can't parse descriptor\n\n"}}
        port = {"addwallet": "error: Can't parse descriptor", "listwallets": '["Default"]'}
        legacy = {"addwallet": "error: Can't parse descriptor\n\nFailed", "listwallets": '["Default"]'}
        self.assertEqual(orchestrator.compare("host_addwallet", {"cmd": "host_addwallet"}, port, legacy, False, [entry])[1]["id"], "e")
        other = {"addwallet": "error: Some keys don't belong to the Testnet network!", "listwallets": '["Default"]'}
        self.assertIsNone(orchestrator.compare("host_addwallet", {"cmd": "host_addwallet"}, port, other, False, [entry])[1])
        entry = {"id": "e", "state": "accepted", "reference": "", "kinds": ["descriptor_parse"], "when": {"port_error": "OutOfSlice"}}
        self.assertEqual(orchestrator.compare("descriptor_parse", {"cmd": "descriptor_parse"}, refused("OutOfSlice"), {"ok": True}, False, [entry])[1]["id"], "e")
        self.assertIsNone(orchestrator.compare("descriptor_parse", {"cmd": "descriptor_parse"}, refused("ValueError"), {"ok": True}, False, [entry])[1])

    def test_a_family_is_claimed_by_the_lines_of_the_two_sides(self):
        entry = {"id": "e", "state": "open", "reference": "#2", "kinds": ["host_verify_address"],
                 "when": {"verdict": ["refusal-text"], "port_line_prefix": "error: Unknown error ",
                          "legacy_line_prefix": "error: Unknown error"}}
        device = {"addwallet": "none", "line": "error: Unknown error"}
        port = dict(device, line="error: Unknown error invalid syntax for integer with base 10: '1h'")
        self.assertEqual(orchestrator.compare("host_verify_address", {"cmd": "host_verify_address"}, port, device, False, [entry])[1]["id"], "e")
        other = dict(device, line="error: Can't find wallet owning address bc1q")
        self.assertIsNone(orchestrator.compare("host_verify_address", {"cmd": "host_verify_address"}, port, other, False, [entry])[1])
        self.assertIsNone(orchestrator.compare("host_verify_address", {"cmd": "host_verify_address"}, device, device, False, [entry])[1])

    def test_the_families_of_the_doors_claim_what_is_theirs(self):
        # the answers of the two sides on the least case of each family, as the run of
        # 2026-12-19 read them; the port prints the line of the legacy since #176 was
        # taken out: what is left of the request after its first 240 bytes
        ledger = orchestrator.load_ledger()
        confirmed = {"screen": "mnemonic.imported", "words": WORDS, "line": "success", "after": "73c5da0a"}
        shown = {"screen": "MnemonicPrompt", "words": WORDS, "line": "error: User cancelled", "after": "73c5da0a"}
        refused = {"screen": "", "words": "", "line": REFUSED_ECHO + "'", "after": "none"}

        def claim(kind, request, port, device):
            return orchestrator.compare(kind, {"cmd": kind, "request": request}, port, device, False, ledger)

        self.assertEqual(claim("host_import_mnemonic", WORDS, confirmed, shown)[1]["id"], "import-answer")
        # a text that makes no mnemonic: the two refuse with the same line, and parity
        # claims nothing (the entry `import-refused-text` left with #176)
        self.assertEqual(claim("host_import_mnemonic", " " + WORDS, refused, refused), ("parity", None))
        self.assertNotIn("import-refused-text", [entry["id"] for entry in ledger])
        # the other forms of the device open its screen; the model refuses the request as one
        # no app knows
        digital = "0000" * 11 + "0003"
        self.assertEqual(claim("host_import_mnemonic", digital, refused, shown)[1]["id"],
                         "import-other-forms")
        # a first word that is no command, with what the model used to read by the shape of
        # the request behind it: the word names nothing and nothing more is read, the two
        # refuse with the same line, and parity claims nothing (#506 taken out)
        self.assertEqual(claim("host_import_mnemonic", "abandon index=0", refused, refused), ("parity", None))
        # a word that is the name of a row the table detects by the payload, and the prefix of
        # no app of the device: the request is tried as a mnemonic, word and all
        self.assertEqual(claim("host_import_mnemonic", "import_mnemonic " + WORDS, refused, refused), ("parity", None))
        for gone in ("door-routing-by-shape", "door-routing-by-word"):
            self.assertNotIn(gone, [entry["id"] for entry in ledger])
        # where the two read alike, parity claims nothing
        verdict, entry = claim("host_import_mnemonic", WORDS, dict(confirmed, line="error: User cancelled"), shown)
        self.assertEqual((verdict, entry), ("parity", None))
        verdict, entry = claim("host_backup", "bip39: " + WORDS, dict(confirmed, screen="prompt.backup"), dict(shown, screen="Prompt", line="success"))
        self.assertEqual((verdict, entry), ("parity", None))

    def test_the_ledger_of_the_tree_is_well_formed(self):
        ledger = orchestrator.load_ledger()
        self.assertTrue(ledger)
        seen = set()
        for entry in ledger:
            self.assertIn(entry.get("state"), ("open", "accepted"), entry)
            self.assertTrue(entry.get("reference"), entry)
            self.assertTrue(entry.get("note"), entry)
            self.assertTrue(entry["kinds"], entry)
            for kind in entry["kinds"]:
                self.assertTrue(kind == "*" or kind in orchestrator.KINDS, (entry["id"], kind))
            when = entry.get("when", {})
            for verdict in when.get("verdict", []):
                self.assertIn(verdict, VERDICTS, (entry["id"], verdict))
            if "tag" in when:
                self.assertIn(when["tag"], TAGS, (entry["id"], when["tag"]))
            for key in when:
                self.assertRegex(key, r"^(verdict|tag|[a-z]+_(error|status)|[a-z]+_(line|addwallet|listwallets)_prefix)$", (entry["id"], key))
            shape = json.dumps([entry["kinds"], when], sort_keys=True)
            self.assertNotIn(shape, seen, ("two entries claim the same cases", entry["id"]))
            seen.add(shape)


class TheTags(unittest.TestCase):
    def test_the_steps_of_a_path(self):
        self.assertEqual(orchestrator.tags({"cmd": "path_parse", "path": "m/84h/0h/0h"}), set())
        self.assertEqual(orchestrator.tags({"cmd": "path_parse", "path": "m/0x10/0X10'/0b11h/0o17H"}), {"path:radix"})
        self.assertEqual(orchestrator.tags({"cmd": "path_parse", "path": "m/1__0h/1_0'"}), {"path:underscore"})
        self.assertEqual(orchestrator.tags({"cmd": "path_parse", "path": "m/1\x0bH/\x0b1'"}), {"path:vtab"})
        self.assertEqual(orchestrator.tags({"cmd": "path_parse", "path": "m/-1/-2h"}), {"path:negative"})
        self.assertEqual(orchestrator.tags({"cmd": "path_parse", "path": "m/2147483648h/4294967296"}), {"path:range"})
        self.assertEqual(orchestrator.tags({"cmd": "path_parse", "path": "m/1z3/2h"}), {"path:garbage"})
        self.assertEqual(orchestrator.tags({"cmd": "path_parse", "path": "m/0x10/1z3/2147483648'"}), {"path:radix", "path:garbage", "path:range"})

    def test_the_request_of_a_host(self):
        self.assertEqual(orchestrator.tags({"cmd": "host_xpub", "args": "m/0x10"}), {"path:radix"})
        self.assertEqual(orchestrator.tags({"cmd": "host_signmessage", "args": "m/0 ascii:0x10"}), set())
        self.assertEqual(orchestrator.tags({"cmd": "host_signmessage", "args": "m/_1 base64:aGk="}), {"path:underscore", "msg:base64"})

    def test_the_paths_and_the_indexes_of_the_address_commands(self):
        self.assertEqual(orchestrator.tags({"cmd": "host_showaddr", "args": "wpkh m/84h/1h/0h/0/5", "owned": True}), {"addr:owned"})
        self.assertEqual(orchestrator.tags({"cmd": "host_showaddr", "args": "wsh m/0 00", "owned": False}), {"addr:unowned", "addr:redeem"})
        self.assertEqual(orchestrator.tags({"cmd": "host_showaddr", "args": "pkh m/0x10", "owned": False}), {"addr:unowned", "path:radix"})
        self.assertEqual(orchestrator.tags({"cmd": "host_verify_address", "request": "bc1q?index=5&foo=bar", "owned": True}), {"addr:owned"})
        self.assertEqual(orchestrator.tags({"cmd": "host_verify_address", "request": "bitcoin:bc1q?index=0x5", "owned": True}), {"addr:owned", "index:radix"})
        self.assertEqual(orchestrator.tags({"cmd": "host_verify_address", "request": "bc1q?index=1_0", "owned": False}), {"addr:unowned", "index:radix"})
        self.assertEqual(orchestrator.tags({"cmd": "host_verify_address", "request": "bc1q?index=1h", "owned": False}), {"addr:unowned", "index:invalid"})
        self.assertEqual(orchestrator.tags({"cmd": "host_verify_address", "request": "bc1q?foo=1", "owned": False}), {"addr:unowned"})
        self.assertEqual(orchestrator.tags({"cmd": "host_showaddr_multi", "args": "wsh m/0 00", "owned": True,
                                            "add": "Multi&wsh(multi(2,a,b))"}), {"addr:owned", "addr:redeem", "addr:multi"})
        self.assertEqual(orchestrator.tags({"cmd": "host_verify_address_multi", "request": "bc1q?index=0x5", "owned": False,
                                            "add": "Multi&sh(multi(1,a))"}), {"addr:unowned", "index:radix", "addr:multi"})
        self.assertEqual(orchestrator.tags({"cmd": "host_showaddr", "args": "wpkh m/0", "owned": True,
                                            "add": "mine&wsh(multi(1,a))"}), {"addr:owned", "addr:multi"})

    def test_the_request_of_a_door(self):
        def tags(request, kind="host_import_mnemonic", **case):
            return orchestrator.tags(dict(case, cmd=kind, request=request))
        self.assertEqual(tags(WORDS), {"key:none", "door:text", "door:words-valid"})
        self.assertEqual(tags(WORDS, words=WORDS), {"key:before", "door:text", "door:words-valid"})
        self.assertEqual(tags(" " + WORDS), {"key:none", "door:text", "door:words-invalid", "door:blank-ascii"})
        self.assertEqual(tags(WORDS.replace(" ", "\xa0", 1)), {"key:none", "door:text", "door:words-invalid", "door:blank-other"})
        self.assertEqual(tags("0" * 48), {"key:none", "door:digital", "door:other-form"})
        self.assertEqual(tags("0123456789abcdef"), {"key:none", "door:binary", "door:other-form"})
        self.assertEqual(tags("abandon index=0"), {"key:none", "door:text", "door:words-invalid", "door:shaped"})
        self.assertEqual(tags("abandon&wsh(x)"), {"key:none", "door:text", "door:words-invalid", "door:shaped"})
        # behind no first word the device reads the shape too: not a case of the model alone
        self.assertEqual(tags("wpkh(x)&" + "x" * 30), {"key:none", "door:text", "door:words-invalid"})
        self.assertEqual(tags("import_mnemonic " + WORDS), {"key:none", "door:text", "door:words-invalid", "door:worded"})
        self.assertEqual(tags("verify_address " + WORDS), {"key:none", "door:text", "door:words-invalid", "door:worded"})
        self.assertEqual(tags("bip39: " + WORDS, "host_backup"), {"key:none", "door:text", "door:app", "door:words-valid"})
        self.assertEqual(tags("bip39:\t" + WORDS, "host_backup"), {"key:none", "door:text", "door:words-invalid", "door:blank-ascii"})
        self.assertEqual(tags("bip39:  " + WORDS + "\xa0", "host_backup"),
                         {"key:none", "door:text", "door:app", "door:words-invalid", "door:blank-ascii", "door:blank-other"})

    def test_descriptors_names_payloads_and_words(self):
        self.assertEqual(orchestrator.tags({"cmd": "descriptor_parse", "descriptor": "tr(xpub)"}), {"desc:taproot"})
        self.assertEqual(orchestrator.tags({"cmd": "host_addwallet", "args": "wpkh(xpub)"}), {"name:none"})
        self.assertEqual(orchestrator.tags({"cmd": "host_addwallet", "args": "&wpkh(xpub)"}), {"name:empty"})
        self.assertEqual(orchestrator.tags({"cmd": "host_addwallet", "args": "a&b&tr(xpub)"}), {"name:ampersand", "desc:taproot"})
        self.assertEqual(orchestrator.tags({"cmd": "host_addwallet", "args": "  spaced  &wpkh(xpub)"}), {"name:blanks"})
        self.assertEqual(orchestrator.tags({"cmd": "host_addwallet", "args": "\xe9t\xe9&wpkh(xpub)"}), {"name:non-ascii"})
        self.assertEqual(orchestrator.tags({"cmd": "qr_bcur_parts", "data": "", "max_part_len": 10}), {"qr:empty"})
        self.assertEqual(orchestrator.tags({"cmd": "mnemonic_is_valid", "words": WORDS}), set())
        self.assertEqual(orchestrator.tags({"cmd": "seed", "words": WORDS.replace(" ", "\t", 1)}), {"mnemonic:blanks"})


class TheCases(unittest.TestCase):
    def test_a_seed_makes_the_same_cases_twice(self):
        first = orchestrator.generate("a-seed", 4, list(orchestrator.KINDS))
        second = orchestrator.generate("a-seed", 4, list(orchestrator.KINDS))
        self.assertEqual(first, second)
        self.assertEqual(len(first), 4 * len(orchestrator.KINDS))
        self.assertEqual(len({case["id"] for case in first}), len(first))
        self.assertEqual(len({json.dumps(case, sort_keys=True) for case in first}), len(first))
        self.assertNotEqual(first, orchestrator.generate("another", 4, list(orchestrator.KINDS)))

    def test_every_case_names_its_kind_and_reads_back_as_it_was_made(self):
        for case in orchestrator.generate("fields", 30, list(orchestrator.KINDS)):
            self.assertIn(case["cmd"], orchestrator.KINDS)
            self.assertIsInstance(case["id"], int)
            self.assertEqual(json.loads(json.dumps(case)), case)

    def test_a_case_is_written_as_the_bytes_a_host_sends(self):
        # the JSON of MicroPython reads an escaped pair of surrogates as two lone ones
        case = {"cmd": "host_signmessage", "args": "m ascii:unicode \U0001d54d é\x0b"}
        line = orchestrator.wire(case)
        self.assertIn("\U0001d54d é", line)
        self.assertNotIn("\\ud", line)
        self.assertEqual(line.encode("utf-8").count("\U0001d54d".encode("utf-8")), 1)
        self.assertEqual(json.loads(line), case)
        for made in orchestrator.generate("wire", 200, list(orchestrator.KINDS)):
            self.assertEqual(json.loads(orchestrator.wire(made)), made)
            self.assertNotIn("\\ud", orchestrator.wire(made))

    def test_an_address_the_tool_derives_a_third_way(self):
        # what the oracle of 2026-12-18 and the port answer for the test mnemonic
        self.assertEqual(orchestrator.fingerprint_of(WORDS, ""), "73c5da0a")
        self.assertEqual(orchestrator.address_of(WORDS, "", "m/84h/0h/0h/0/0", "wpkh", "main"), "bc1qcr8te4kr609gcawutmrza0j4xv80jy8z306fyu")
        self.assertEqual(orchestrator.address_of(WORDS, "", "m/49h/0h/0h/0/0", "sh-wpkh", "main"), "37VucYSaXLCAsxYyAPfbSi9eh4iEcbShgf")
        self.assertEqual(orchestrator.address_of(WORDS, "", "m/44h/0h/0h/0/0", "pkh", "main"), "1LqBGSKuX5yYUonjxT5qGfpUsXKYYWeabA")
        self.assertEqual(orchestrator.address_of(WORDS, "", "m/84h/1h/0h/0/0", "wpkh", "regtest"), "bcrt1q6rz28mcfaxtmd6v789l9rrlrusdprr9pz3cppk")
        with self.assertRaises(ValueError):
            orchestrator.address_of(WORDS, "", "m", "tr", "main")

    def test_the_int_of_micropython(self):
        # what the simulator of the legacy reads (`bin/micropython_unix`, 2026-12-18)
        read = {"5": 5, " 5 ": 5, "+5": 5, "005": 5, "0x5": 5, "1_0": 10, "\x0b1": 1, "007": 7, "-0x10": -16, "0b11": 3,
                "0X5": 5, "0B11": 3, "0O17": 15, "08": 8, "_1": 1, "1_": 1, "1__0": 10, "0x_5": 5, "0x_5_0": 80,
                "1_000": 1000, "-_1": -1, "_": 0, "0x_": 0, "-_": 0, " _ ": 0}
        self.assertEqual([orchestrator._mp_int(text) for text in read], list(read.values()))
        for text in ["0x", "0X", "0b", "1h", "", "1.0", "0xg", "0b12", "0o18", "+", "-", "00x10", "_0x5", "0_x5",
                     "_-1", "-\x0b1", "\xa01", "1\xa0", "1 0", "1e3", "\u0663"]:
            self.assertIsNone(orchestrator._mp_int(text), text)

    def test_the_keys_of_the_table_are_the_test_mnemonic_s_own(self):
        # every key of the table passes its checksum, and under its version are the bytes
        # `xpub_of` derives for the test mnemonic
        alphabet = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"

        def fields(text):
            number = 0
            for char in text:
                number = number * 58 + alphabet.index(char)
            raw = number.to_bytes(82, "big")
            self.assertEqual(hashlib.sha256(hashlib.sha256(raw[:-4]).digest()).digest()[:4], raw[-4:], text)
            return raw[4:-4]

        for (coin, derivation), (plain, slip) in orchestrator.KEYS.items():
            derived = fields(orchestrator.xpub_of(orchestrator.TEST_WORDS, "", "m/" + derivation, coin))
            self.assertEqual(fields(plain), derived, (coin, derivation))
            self.assertEqual(fields(slip), derived, (coin, derivation))
        self.assertTrue(orchestrator.xpub_of(orchestrator.TEST_WORDS, "", "m/0", "0").startswith("xpub"))
        self.assertTrue(orchestrator.xpub_of(orchestrator.TEST_WORDS, "", "m/0", "1").startswith("tpub"))

    def test_a_wallet_with_a_policy_is_asked_with_its_own_script(self):
        alphabet = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"

        def passes_checksum(text):
            number = 0
            for char in text:
                number = number * 58 + alphabet.index(char)
            raw = number.to_bytes(82, "big")
            self.assertEqual(hashlib.sha256(hashlib.sha256(raw[:-4]).digest()).digest()[:4], raw[-4:], text)

        def wallet(case):
            """The wrapper, the m of the m-of-n, whether the wallet sorts its keys, the keys."""
            _, descriptor = case["add"].split("&", 1)
            if descriptor.startswith("sh(wsh("):
                wrapper, inner = "sh-wsh", descriptor[7:-2]
            elif descriptor.startswith("sh("):
                wrapper, inner = "sh", descriptor[3:-1]
            else:
                self.assertTrue(descriptor.startswith("wsh("), descriptor)
                wrapper, inner = "wsh", descriptor[4:-1]
            ordered = inner.startswith("sortedmulti(")
            needed, rest = inner[inner.index("(") + 1:-1].split(",", 1)
            keys = [rest] if ",[" not in rest else [rest.split(",[")[0]] + ["[" + key for key in rest.split(",[")[1:]]
            return wrapper, int(needed), ordered, keys

        def prefix(network, wrapper):
            self.assertIn(network, ("main", "test", "regtest", "signet"))
            return ("bc1q" if network == "main" else "bcrt1q" if network == "regtest" else "tb1q") \
                if wrapper == "wsh" else ("3" if network == "main" else "2")

        shown = orchestrator.generate("policy", 200, ["host_showaddr_multi"])
        self.assertGreater(sum(1 for case in shown if case["owned"]), 50)
        for case in shown:
            wrapper, needed, ordered, keys = wallet(case)
            self.assertLessEqual(needed, len(keys), case)
            self.assertIn(len(keys), (2, 3), case)
            # one account for each key, of the coin of the network, its key of the coin's version
            origins = [key.split("]")[0] for key in keys]
            self.assertEqual(len(set(origins)), len(keys), case)
            for key in keys:
                self.assertRegex(key.split("]")[0], r"^\[[0-9a-f]{8}/(48|84)h/[01]h/[0-3]h$")
                self.assertEqual(key.split("]")[0].split("/")[2], "0h" if case["network"] == "main" else "1h")
                extended = key.split("]", 1)[1]
                self.assertIn(extended.rsplit("/", 2)[-2], ("{0,1}", "0"), case)
                self.assertEqual(extended.startswith("tpub"), case["network"] != "main", case)
                passes_checksum(extended.split("/")[0])
            asked, path, hexed = case["args"].split(" ")
            self.assertIn(asked, ("wsh", "sh-wsh", "sh"))
            self.assertRegex(path, r"^(m|[0-9a-f]{8})/(48|84)h/[01]h/[0-3]h/[01]/[0-9]+$|^[0-9a-f]{8}/[01]/[0-9]+$")
            script = bytes.fromhex(hexed)
            self.assertEqual((script[0] - 0x50, script[-2] - 0x50, script[-1]), (needed, len(keys), 0xAE), case)
            pushed = [script[1 + 34 * i:35 + 34 * i] for i in range(len(keys))]
            self.assertEqual(len(script), 3 + 34 * len(keys), case)
            self.assertTrue(all(item[:1] == b"\x21" and item[1] in (2, 3) for item in pushed), case)
            if ordered and case["owned"]:
                self.assertEqual(pushed, sorted(pushed), case)
            if case["owned"]:
                self.assertEqual(asked, wrapper, case)
                self.assertTrue(case["expected"].startswith(prefix(case["network"], wrapper)), case)
            else:
                self.assertNotIn("expected", case)
        verified = orchestrator.generate("policy-v", 200, ["host_verify_address_multi"])
        self.assertGreater(sum(1 for case in verified if case["owned"]), 30)
        for case in verified:
            wrapper, needed, ordered, keys = wallet(case)
            scheme, rest = case["request"].split(":", 1)
            self.assertEqual(scheme.lower(), "bitcoin")
            address, index = rest.split("?index=")
            self.assertTrue(address.startswith(prefix(case["network"], wrapper)), case)
            if case["owned"]:
                self.assertIn(orchestrator._mp_int(index.split("&")[0]), (0, 1, 5), case)

    def test_the_address_commands_make_what_the_wallets_app_reads(self):
        shown = orchestrator.generate("showaddr", 300, ["host_showaddr"])
        self.assertGreater(sum(1 for case in shown if case["owned"]), 30)
        for case in shown:
            parts = case["args"].split(" ")
            if case["owned"]:
                # the `Default` wallet owns the addresses in the form `wpkh` only
                self.assertEqual(parts[0], "wpkh")
            if parts[0] in ("wsh", "sh-wsh", "sh"):
                self.assertEqual(len(parts), 3, case)
        verified = orchestrator.generate("verify", 300, ["host_verify_address"])
        self.assertGreater(sum(1 for case in verified if case["owned"]), 30)
        for case in verified:
            request = case["request"]
            # the scheme of Bitcoin ahead: the index comes where the first 40 bytes of the
            # wallets app of the device do not reach
            self.assertTrue(request.startswith(("bitcoin:", "BITCOIN:")), request)

    def test_the_two_doors_are_asked_what_a_host_sends_a_mnemonic(self):
        for kind in ("host_import_mnemonic", "host_backup"):
            for case in orchestrator.generate("doors", 400, [kind]):
                request = case["request"]
                # never empty (src/hosts/usb.py:70-73) and never the request of another app
                self.assertTrue(request, case)
                self.assertIsNone(doors.claimed_elsewhere(request.encode()), case)
                self.assertIn(case["network"], orchestrator.NETWORKS)
        backups = orchestrator.generate("doors", 400, ["host_backup"])
        self.assertTrue(all(case["request"].startswith("bip39:") for case in backups))
        self.assertGreater(sum("door:app" in orchestrator.tags(case) for case in backups), 150)
        tags = [orchestrator.tags(case) for case in orchestrator.generate("doors", 400, ["host_import_mnemonic"])]
        for wanted, least in (("door:words-valid", 60), ("door:other-form", 60), ("door:shaped", 15),
                              ("door:worded", 10), ("door:blank-other", 5), ("key:before", 100), ("key:none", 100)):
            self.assertGreater(sum(wanted in found for found in tags), least, wanted)

    def test_slip132_is_asked_the_way_the_device_asks_it(self):
        for case in orchestrator.generate("slip", 50, ["slip132"]):
            self.assertEqual((case["default"], case["network"] in orchestrator.NETWORKS), ("xpub", True))

    def test_bcur_parts_never_go_below_five_characters_a_part(self):
        for case in orchestrator.generate("qr", 200, ["qr_bcur_parts"]):
            self.assertGreaterEqual(case["max_part_len"], 5)

    def test_a_row_of_the_first_run_comes_in_the_fields_of_this_one(self):
        self.assertEqual(orchestrator.adapt({"cmd": "aead_encrypt", "key_hex": "00", "adata_hex": "", "plaintext_hex": "01", "iv_hex": "02"}),
                         {"cmd": "aead_encrypt", "key": "00", "adata": "", "plaintext": "01", "iv": "02"})
        self.assertEqual(orchestrator.adapt({"cmd": "xpub_export", "path": "m/0", "words": "w"}), {"cmd": "xpub_export", "derivation": "m/0", "words": "w"})
        self.assertEqual(orchestrator.adapt({"cmd": "descriptor_policy", "descriptor": "pk(x)"})["cmd"], "descriptor_wallet")
        self.assertEqual(orchestrator.adapt({"cmd": "signmessage", "path": "m/0", "message": "ascii:a"})["cmd"], "host_signmessage")

    def test_a_driver_of_another_day_is_refused_before_a_case_is_asked(self):
        with tempfile.TemporaryDirectory() as held:
            for said in ('{"id": 0, "answer": {"unreachable": "unknown command \\"hello\\""}}',
                         '{"id": 0, "answer": {"commands": ["path_parse"]}}'):
                driver = Path(held) / "driver.py"
                driver.write_text("#!%s\nimport sys\nfor line in sys.stdin:\n    print(%r, flush=True)\n" % (sys.executable, said))
                driver.chmod(0o755)
                port = orchestrator.Port(driver)
                with self.assertRaises(SystemExit) as refused:
                    port.start()
                self.assertIn("cargo build -p specte-fuzz-driver", str(refused.exception))
                self.assertIsNone(port.process)

    def test_what_is_read_back(self):
        rows = [
            json.dumps({"id": 7, "kind": "path_parse", "case": {"path": "m/0"}, "port": {}, "legacy": {}, "verdict": "parity"}),
            json.dumps({"case": {"id": 8, "cmd": "path_parse", "path": "m/1"}, "verdict": "MISMATCH"}),
            json.dumps({"case": {"id": 9, "cmd": "path_parse", "path": "m/1"}, "verdict": "match"}),
            json.dumps({"cmd": "path_parse", "id": 10, "verdict": "match"}),
            json.dumps({"id": 11, "cmd": "path_parse", "path": "m/2"}),
            "",
        ]
        with tempfile.TemporaryDirectory() as held:
            path = Path(held) / "rows.jsonl"
            path.write_text("\n".join(rows) + "\n")
            cases = orchestrator.read_cases([str(path)])
        self.assertEqual([(case["id"], case["path"]) for case in cases], [(7, "m/0"), (8, "m/1"), (11, "m/2")])


class TheDoors(unittest.TestCase):
    """What never reaches a door of a mnemonic on the device (`doors.py`)."""

    def test_what_claims_a_request_before_the_doors(self):
        self.assertEqual(doors.claimed_elsewhere(b""), "the USB host")
        for request, app in [(b"fingerprint", "xpubs"), (b"xpub m/0", "xpubs"), (b"getrandom 16", "getrandom"),
                             (b"getlabel a", "label"), (b"setlabel a=b", "label"), (b"slip77 x", "blindingkeys"),
                             (b"signmessage m ascii:x", "signmessage"), (b"addwallet a&wpkh(x)", "wallets"),
                             (b"listwallets", "wallets"), (b"sign x", "wallets"), (b"showaddr wpkh m/0", "wallets"),
                             (b'{"name": "x"}', "compatibility"), (b"# coldcard", "compatibility"),
                             (b"Name: x", "compatibility"), (b"wpkh(xpub)&" + b"x" * 30, "wallets"),
                             (b"bitcoin:bc1q?index=0", "wallets"), (b"cHNidP8B" + b"A" * 30, "wallets"),
                             (b"UR:BYTES/1" + b"A" * 30, "wallets"), (b"tr(x)?index=0" + b"y" * 30, "wallets")]:
            self.assertEqual(doors.claimed_elsewhere(request), app, request)

    def test_what_the_doors_are_asked(self):
        for request in [WORDS, " ", "abandon", "abandon&wsh(x)", "abandon index=0", "0123456789abcdef0123456789abcdef",
                        "0" * 48, "import_mnemonic " + WORDS, WORDS + " " * 200]:
            self.assertIsNone(doors.claimed_elsewhere(request.encode()), request)
        # the backup app is a door's, by its first word alone
        self.assertIsNone(doors.claimed_elsewhere(("bip39: " + WORDS).encode()))
        self.assertIsNone(doors.claimed_elsewhere(("bip39:\t" + WORDS).encode()))


class TheCurve(unittest.TestCase):
    """The multiplication of the generator that the address derivation stands on."""

    def test_the_generator_is_multiplied_as_by_hand(self):
        rng = random.Random("the-curve")
        for number in [0, 1, 2, 15, 16, 17, 2 ** 128 - 1, 2 ** 128 + 1, 2 ** 255,
                       orchestrator._CURVE_N - 1, orchestrator._CURVE_N + 5, 2 ** 256 + 12345,
                       *(rng.getrandbits(256) for _ in range(40))]:
            self.assertEqual(orchestrator._point_mul(number),
                             orchestrator._point_mul_by_hand(number), number)

    def test_the_sum_of_two_multiplications_is_the_multiplication_of_the_sum(self):
        rng = random.Random("the-sum")
        for _ in range(20):
            one, other = rng.getrandbits(200), rng.getrandbits(200)
            self.assertEqual(orchestrator._point_add(orchestrator._point_mul(one),
                                                      orchestrator._point_mul(other)),
                             orchestrator._point_mul(one + other))


if __name__ == "__main__":
    unittest.main()
