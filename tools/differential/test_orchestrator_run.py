#!/usr/bin/env python3
"""The tests of `orchestrator.py` that run the two sides: the driver of the port and the
legacy simulator.

    .venv/bin/python tools/differential/test_orchestrator_run.py -v

A test is skipped where either binary is missing. The gate runs this file where it has the
oracle (the tag `oracle` of its list `tools_tests`), and its `cargo test` leaves the driver
built (`rust/fuzz-driver/tests/hello.rs`): so every landing asks a fixed handful of cases
of every kind of the port and of the device.
"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import orchestrator  # noqa: E402

WORDS = orchestrator.TEST_WORDS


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
        for case in orchestrator.generate("owned", 80, ["host_showaddr", "host_verify_address",
                                                        "host_showaddr_multi", "host_verify_address_multi"]):
            if not case["owned"]:
                continue
            port, legacy = self.port.ask(case), self.legacy.ask(case)
            if "unreachable" in port or "unreachable" in legacy:
                # no key of these words
                continue
            verifying = case["cmd"] in ("host_verify_address", "host_verify_address_multi")
            if verifying:
                self.assertEqual(legacy["line"], "success", (case, legacy))
                if "index:radix" in orchestrator.index_tags(case["request"]):
                    # the port reads the index another way (#467): claimed, or a finding
                    verdict, entry = orchestrator.compare(case["cmd"], case, port, legacy, False, orchestrator.load_ledger())
                    self.assertIsNotNone(entry, (case, port, verdict))
                    continue
            verdict, entry = orchestrator.compare(case["cmd"], case, port, legacy, False, orchestrator.load_ledger())
            self.assertEqual((verdict, entry), ("parity", None), (case, port, legacy))
            if verifying:
                self.assertEqual(port["line"], "success", (case, port))
            elif "expected" in case:
                # a wallet with a policy: the address of the script the tool built
                self.assertEqual(port["line"], case["expected"], case)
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


    def test_the_test_words_go_through_the_two_doors_alike(self):
        self.port.start()
        self.legacy.start()
        ledger = orchestrator.load_ledger()
        asked = 0
        for kind, request, screen in (("host_import_mnemonic", WORDS, "mnemonic.imported"),
                                      ("host_backup", "bip39: " + WORDS, "prompt.backup")):
            case = {"id": 1, "cmd": kind, "request": request, "network": "regtest"}
            port, device = self.port.ask(case), self.legacy.ask(case)
            # the answer of the oracle is one line of JSON: what the legacy prints on the way
            # is not on its standard output
            self.assertEqual(set(device), {"screen", "words", "line", "after", "after_asked"}, device)
            self.assertEqual((port["screen"], port["words"], port["after"]), (screen, WORDS, "73c5da0a"), port)
            self.assertEqual((orchestrator.SCREEN_OF[device["screen"]], device["words"], device["after"]),
                             (screen, WORDS, "73c5da0a"), device)
            verdict, entry = orchestrator.compare(kind, case, port, device, False, ledger)
            if kind == "host_backup":
                self.assertEqual((verdict, port["line"], device["line"]), ("parity", "success", "success"), port)
            else:
                # the device loses the answer of a confirmed import (#150): the entry claims it
                self.assertEqual((entry["id"], port["line"], device["line"]),
                                 ("import-answer", "success", "error: User cancelled"), port)
            asked += 1
        # a text the door makes no mnemonic of: both refuse, with the line of the legacy,
        # what is left of the request after its first 240 bytes (#176, taken out)
        case = {"id": 2, "cmd": "host_import_mnemonic", "request": " " + WORDS, "network": "regtest"}
        port, device = self.port.ask(case), self.legacy.ask(case)
        self.assertEqual((port["screen"], device["screen"], port["after"], device["after"]), ("", "", "none", "none"))
        self.assertEqual(device["line"], "error: Can't find matching app for this request:\n\n b''", device)
        self.assertEqual(port["line"], device["line"], port)
        self.assertEqual(orchestrator.compare(case["cmd"], case, port, device, False, ledger), ("parity", None))
        # the same over 240 bytes: the hundred bytes that follow them (a text that makes no
        # mnemonic, 240 bytes of it)
        case = {"id": 3, "cmd": "host_import_mnemonic",
                "request": "nonsense " + "x" * 231 + " left of it", "network": "regtest"}
        port, device = self.port.ask(case), self.legacy.ask(case)
        self.assertEqual((port["screen"], device["screen"], port["after"], device["after"]), ("", "", "none", "none"))
        self.assertEqual(port["line"], device["line"], (port, device))
        self.assertEqual(port["line"], "error: Can't find matching app for this request:\n\n b' left of it'", port)
        self.assertEqual(orchestrator.compare(case["cmd"], case, port, device, False, ledger), ("parity", None))
        self.assertEqual(asked, 2)

    def test_every_kind_on_a_fixed_handful_is_at_parity_or_known(self):
        # what the gate leans on: on a fixed handful of cases of every kind the port answers
        # as the device does, or the difference is an entry of the ledger
        self.port.start()
        self.legacy.start()
        ledger = orchestrator.load_ledger()
        cases = orchestrator.generate("the-gate", 12, list(orchestrator.KINDS))
        self.assertEqual({case["cmd"] for case in cases}, set(orchestrator.KINDS))
        counted = {}
        for case in cases:
            port, legacy = self.port.ask(case), self.legacy.ask(case)
            verdict, entry = orchestrator.compare(case["cmd"], case, port, legacy, False, ledger)
            self.assertTrue(
                verdict in ("parity", "unreachable-input") or entry is not None,
                (case, port, legacy, verdict),
            )
            name = "known" if entry else verdict
            counted[name] = counted.get(name, 0) + 1
        self.assertIn("parity", counted, counted)


if __name__ == "__main__":
    unittest.main()
