#!/usr/bin/env python3
"""The tests of `orchestrator.py`, the differential run of the port against the legacy.

    .venv/bin/python tools/differential/test_orchestrator.py -v

The verdicts, the ledger and the tags are tried on answers made here, without the driver
and without the oracle. One test runs the two of them on a handful of cases, and is
skipped where either binary is missing.
"""

from __future__ import annotations

import json
import random
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import orchestrator  # noqa: E402

WORDS = orchestrator.TEST_WORDS
VERDICTS = {
    "parity", "class-mismatch", "value-mismatch", "port-refuses", "legacy-refuses", "line-mismatch",
    "refusal-text", "port-panic", "port-crashed", "legacy-crashed", "out-of-domain", "driver-gap",
    "oracle-gap", "unreachable-input",
}
TAGS = {
    "path:radix", "path:underscore", "path:vtab", "path:negative", "path:range", "path:garbage",
    "msg:base64", "desc:taproot", "name:none", "name:empty", "name:ampersand", "name:blanks",
    "name:non-ascii", "qr:empty", "mnemonic:blanks",
}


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


class TheRun(unittest.TestCase):
    """The two processes on a handful of real cases: skipped without the binaries."""

    def setUp(self):
        if not orchestrator.DRIVER.is_file():
            self.skipTest("no driver at %s: cargo build -p specte-fuzz-driver" % orchestrator.DRIVER)
        try:
            self.root = orchestrator.default_legacy_root()
        except SystemExit as error:
            self.skipTest(str(error))
        if not (self.root / "bin" / "micropython_unix").is_file():
            self.skipTest("no oracle binary in %s" % self.root)
        self.held = tempfile.TemporaryDirectory(prefix="specte-diff-")
        self.port = orchestrator.Port(orchestrator.DRIVER)
        self.legacy = orchestrator.Legacy(self.root, Path(self.held.name))

    def tearDown(self):
        self.port.stop()
        self.legacy.stop()
        self.held.cleanup()

    def test_a_handful_of_cases_ends_on_parity_or_on_an_entry_of_the_ledger(self):
        self.port.start()
        self.legacy.start()
        cases = [case for kind in ("host_xpub", "path_parse", "aead_encrypt") for case in orchestrator.generate("the-run", 8, [kind])]
        seen = set()
        for case in cases:
            port, legacy = self.port.ask(case), self.legacy.ask(case)
            verdict, entry = orchestrator.compare(case["cmd"], case, port, legacy, False, orchestrator.load_ledger())
            # `compare` gives the verdict and the entry that claims it: a claimed divergence
            # keeps its verdict and is `known` in the summary of a run
            self.assertTrue(verdict in ("parity", "unreachable-input") or entry is not None, (case, port, legacy, verdict))
            seen.add("known" if entry else verdict)
        self.assertTrue({"parity", "known"} <= seen, seen)

    def test_the_test_words_give_the_fingerprint_of_the_device_on_both_sides(self):
        self.port.start()
        self.legacy.start()
        case = {"id": 1, "cmd": "host_fingerprint", "words": WORDS, "network": "regtest"}
        self.assertEqual(self.port.ask(case), self.legacy.ask(case))


if __name__ == "__main__":
    unittest.main()
