#!/usr/bin/env python3
"""The tool that keeps the answers of the oracle (`legacy_answers.py`): its reader of the maps,
and the shape of the vectors it wrote. No oracle and no device: the vectors file is what is
judged, with the rule of the legacy's answer said in Python, apart from the Rust that follows it.

  .venv/bin/python -m unittest discover -s rust/board/tools -p 'test_legacy_answers.py'

The last test reads the digests and the counters again with embit of PyPI and is skipped where
that is not in the venv (the docstring of the tool says how it comes).
"""

from __future__ import annotations

import base64
import json
import unittest
from collections import Counter
from pathlib import Path

import legacy_answers as tool

VECTORS = tool.VECTORS
# the legacy answers with, by input: the witness utxo, the partial signatures, the sighash type,
# the redeem script and the witness script, and nothing else; by output, nothing
INPUT_KEYS_OF_THE_ANSWER = {"01", "02", "03", "04", "05"}


def the_vectors() -> dict:
    return json.loads(VECTORS.read_text(encoding="utf-8"))


def b64(text: str) -> bytes:
    return base64.b64decode("".join(text.split()))


class TheMaps(unittest.TestCase):
    """The reader and the writer of the maps: the bytes, and nothing made of them."""

    def setUp(self) -> None:
        self.tx = bytes(range(40))
        self.global_map = [(b"\x00", self.tx), (b"\xfb", b"\x00\x00\x00\x00")]
        self.input_map = [(b"\x01", b"\x22" * 31), (b"\x09abc", b"drop me")]
        self.psbt = tool.MAGIC + b"\x01\x00" + bytes([len(self.tx)]) + self.tx \
            + b"\x01\xfb\x04\x00\x00\x00\x00" + b"\x00" \
            + b"\x01\x01\x1f" + b"\x22" * 31 + b"\x04\x09abc\x07drop me" + b"\x00" \
            + b"\x00"

    def test_the_maps_are_read_as_they_are_written(self) -> None:
        maps = tool.maps_of(self.psbt)
        self.assertEqual(maps, [self.global_map, self.input_map, []])
        self.assertEqual(tool.bytes_of(maps), self.psbt)
        self.assertEqual(tool.fields(maps[1]), ["01", "09"])

    def test_a_text_that_is_not_a_psbt_is_refused(self) -> None:
        with self.assertRaises(ValueError):
            tool.maps_of(b"psbt\xfe" + self.psbt[5:])
            tool.maps_of(b"psbt\xff")
        with self.assertRaises(ValueError):
            tool.maps_of(b"")

    def test_the_lengths_of_every_size(self) -> None:
        for number in (0, 0xfc, 0xfd, 0xffff, 0x10000, 0xffffffff, 0x100000000):
            written = tool.varint(number)
            self.assertEqual(tool.read_varint(written, 0), (number, len(written)), number)

    def test_moved_puts_the_pairs_of_a_key_type_first_and_changes_nothing_else(self) -> None:
        moved = tool.moved(self.psbt, "fb")
        self.assertEqual(tool.maps_of(moved)[0], [self.global_map[1], self.global_map[0]])
        self.assertEqual(tool.maps_of(moved)[1:], tool.maps_of(self.psbt)[1:])
        self.assertEqual(len(moved), len(self.psbt))
        self.assertEqual(tool.moved(moved, "00"), self.psbt)


class TheVectors(unittest.TestCase):
    """The file the crates replay: whose it is, what it holds, and the rule of the legacy
    that its answers show."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.vectors = the_vectors()

    def test_the_vectors_say_whose_they_are(self) -> None:
        for commit in ("tree", "f469-disco", "embit"):
            self.assertEqual(len(self.vectors["legacy"][commit]), 40, commit)
        self.assertEqual(self.vectors["oracle"]["application"]["commit"], self.vectors["legacy"]["tree"])
        self.assertEqual(self.vectors["oracle"]["application"]["commit"][:7], "fa39eb7")
        self.assertEqual(self.vectors["oracle"]["binary"]["sha256"][:8], "38c55f9d")
        self.assertIn("oracle.rs", self.vectors["about"])

    def test_every_case_holds_a_request_the_answer_and_its_inputs(self) -> None:
        cases = self.vectors["cases"]
        self.assertGreaterEqual(len(cases), 40)
        self.assertEqual(len(cases), len({case["name"] for case in cases}), "names are unique")
        for case in cases:
            with self.subTest(case=case["name"]):
                self.assertEqual(sorted(case), ["inputs", "name", "oracle", "request", "shape", "wallets"])
                asked, got = tool.maps_of(b64(case["request"])), tool.maps_of(b64(case["oracle"]))
                inputs, outputs = tool.counts(asked[0])
                self.assertEqual(len(asked), 1 + inputs + outputs)
                self.assertEqual(len(got), len(asked))
                self.assertTrue(case["inputs"])
                for wallet in case["wallets"]:
                    self.assertIn("&", wallet)

    def test_the_answers_show_the_rule_of_the_legacy(self) -> None:
        """The global map is the request's bytes; an input gives back its witness utxo, its
        signatures, its sighash type and its scripts, never a non-witness utxo, a derivation,
        a final script or an unknown key; an output gives back nothing."""
        keys_seen = set()
        for case in self.vectors["cases"]:
            asked, got = tool.maps_of(b64(case["request"])), tool.maps_of(b64(case["oracle"]))
            self.assertEqual(got[0], asked[0], f"{case['name']}: the global map is the request's")
            inputs, outputs = tool.counts(asked[0])
            self.assertEqual(len(got), 1 + inputs + outputs, case["name"])
            for answered in got[1 + inputs:]:
                self.assertEqual(answered, [], f"{case['name']}: an output gives back nothing")
            for wanted, answered in zip(asked[1:1 + inputs], got[1:1 + inputs]):
                keys = tool.fields(answered)
                wanted_kinds = {key[:1].hex() for key, _ in wanted}
                self.assertTrue(keys, f"{case['name']}: the input keeps something")
                self.assertTrue(set(keys) <= INPUT_KEYS_OF_THE_ANSWER, f"{case['name']}: {keys}")
                self.assertIn("02", keys, f"{case['name']}: a signature on every input")
                for kind in ("01", "03", "04", "05"):
                    self.assertEqual(kind in keys, kind in wanted_kinds, f"{case['name']}: {kind} stays if the input has it")
                keys_seen.update(keys)
        # the shapes are in the set: a nested Segwit input keeps its redeem script, and a
        # sighash type stays
        self.assertTrue({"03", "04"} <= keys_seen)

    def test_the_inputs_say_what_the_oracle_ground(self) -> None:
        rows = [row for case in self.vectors["cases"] for row in case["inputs"]]
        self.assertGreaterEqual(len(rows), 40)
        ground = [row for row in rows if row["grinds"]]
        self.assertGreaterEqual(len(ground), 10, "cases whose first nonce is high: the ones the port got wrong")
        self.assertGreaterEqual(len(rows) - len(ground), 10, "cases whose first nonce is low")
        self.assertGreaterEqual(max(row["grinds"] for row in rows), 2, "a counter past the first")
        for row in rows:
            with self.subTest(path=row["path"], digest=row["digest"][:12]):
                self.assertEqual(sorted(row), ["der", "digest", "fingerprint", "first_nonce_bytes", "grinds", "index", "path", "pubkey", "sighash"])
                self.assertLessEqual(len(bytes.fromhex(row["der"])), 70, "the oracle never answers a high R")
                self.assertEqual(row["fingerprint"], "73c5da0a")
                self.assertEqual(row["sighash"], 1)
                self.assertTrue(any(account in row["path"] for account in ("84h/1h/0h", "44h/1h/0h", "49h/1h/0h")), row["path"])
                if row["grinds"]:
                    self.assertGreater(row["first_nonce_bytes"], 70, "the oracle ground: the first nonce was high")
                else:
                    self.assertLessEqual(row["first_nonce_bytes"], 70, "the first nonce was low")
                self.assertEqual(len(bytes.fromhex(row["digest"])), 32)


class TheVectorsUnderEmbit(unittest.TestCase):
    """The vectors say of themselves what the port has to reproduce: read again with embit,
    the digests and the counters are those of the file."""

    def test_the_rows_are_what_embit_reads_of_the_request_and_the_answer(self) -> None:
        try:
            from embit import bip32  # noqa: F401
        except ImportError as missing:
            self.skipTest(f"embit of PyPI is not in this venv: {missing}")
        vectors = the_vectors()
        keys = tool.Keys()
        self.assertEqual(keys.fingerprint.hex(), "73c5da0a")
        for case in vectors["cases"]:
            rows = tool.inputs_of(keys, case["request"], case["oracle"])
            self.assertEqual(rows, case["inputs"], case["name"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
