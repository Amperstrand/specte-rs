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
    "name:non-ascii", "qr:empty", "mnemonic:blanks", "addr:owned", "addr:unowned",
    "addr:redeem", "index:radix", "index:invalid",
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

    def test_the_address_commands_compare_the_line_the_host_reads(self):
        port = {"addwallet": "success", "line": "bc1qcr8te4kr609gcawutmrza0j4xv80jy8z306fyu"}
        # what became of the wallet added before is said, not compared
        self.assertEqual(orchestrator.verdict_of("host_showaddr", port, dict(port, addwallet="error: x"), False), "parity")
        self.assertEqual(orchestrator.verdict_of("host_verify_address", port, dict(port, line="success"), False), "line-mismatch")
        both = {"addwallet": "none", "line": "error: Unknown error"}
        self.assertEqual(orchestrator.verdict_of("host_verify_address", dict(both, line="error: Unknown error x"), both, False), "refusal-text")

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
        read = ["5", " 5 ", "+5", "005", "0x5", "1_0", "\x0b1", "007", "0x", "-0x10", "0b11"]
        self.assertEqual([orchestrator._mp_int(text) for text in read], [5, 5, 5, 5, 5, 10, 1, 7, 0, -16, 3])
        for text in ["1h", "", "1.0", "_1", "1_", "1__0", "0xg", "0b12", "+", "-", "00x10"]:
            self.assertIsNone(orchestrator._mp_int(text), text)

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

    def test_the_owned_addresses_are_shown_verified_and_alike_on_the_two_sides(self):
        # the address the tool derives itself is the one the device answers, and the port
        self.port.start()
        self.legacy.start()
        asked = 0
        for case in orchestrator.generate("owned", 80, ["host_showaddr", "host_verify_address"]):
            if not case["owned"]:
                continue
            port, legacy = self.port.ask(case), self.legacy.ask(case)
            if "unreachable" in port or "unreachable" in legacy:
                # no key of these words
                continue
            if case["cmd"] == "host_verify_address":
                self.assertEqual(legacy["line"], "success", (case, legacy))
                if "index:radix" in orchestrator.index_tags(case["request"]):
                    # the port reads the index another way (#467): claimed, or a finding
                    verdict, entry = orchestrator.compare(case["cmd"], case, port, legacy, False, orchestrator.load_ledger())
                    self.assertIsNotNone(entry, (case, port, verdict))
                    continue
            verdict, entry = orchestrator.compare(case["cmd"], case, port, legacy, False, orchestrator.load_ledger())
            self.assertEqual((verdict, entry), ("parity", None), (case, port, legacy))
            if case["cmd"] == "host_verify_address":
                self.assertEqual(port["line"], "success", (case, port))
            else:
                script, path = case["args"].split(" ")[:2]
                path = path if path.startswith("m") else "m" + path[8:]
                self.assertEqual(port["line"], orchestrator.address_of(case["words"], case.get("passphrase", ""), path, script, case["network"]), case)
            asked += 1
        self.assertGreater(asked, 5)

    def test_the_test_words_give_the_fingerprint_of_the_device_on_both_sides(self):
        self.port.start()
        self.legacy.start()
        case = {"id": 1, "cmd": "host_fingerprint", "words": WORDS, "network": "regtest"}
        self.assertEqual(self.port.ask(case), self.legacy.ask(case))


if __name__ == "__main__":
    unittest.main()
