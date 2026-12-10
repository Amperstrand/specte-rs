#!/usr/bin/env python3
"""The card recorder without a card: a fake card answers, and the file is what a mock needs.

  .venv/bin/python rust/board/tools/test_card_record.py
"""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import card_record  # noqa: E402
from test_vcard import FakeCard  # noqa: E402


class TheScript(unittest.TestCase):
    def test_the_commands_are_the_ones_the_legacy_sends(self) -> None:
        self.assertEqual(bytes(card_record.SCRIPT[0][1]).hex().upper(), "00A4040006B00B5111CB01")
        self.assertEqual(bytes(card_record.SCRIPT[1][1]).hex().upper(), "B0B20000")


class TheRecording(unittest.TestCase):
    def test_every_exchange_keeps_its_name_its_bytes_and_its_status(self) -> None:
        got = card_record.run(FakeCard(mark=False, echo=False))
        self.assertEqual(got["atr"], "3B858131FE458073C8211084")
        self.assertEqual([e["name"] for e in got["exchanges"]], [name for name, _ in card_record.SCRIPT])
        self.assertEqual(got["exchanges"][0]["request"], "00A4040006B00B5111CB01")
        self.assertEqual((got["exchanges"][0]["response"], got["exchanges"][0]["sw"]), ("", "6A82"))
        self.assertEqual((got["exchanges"][1]["request"], got["exchanges"][1]["sw"]), ("B0B20000", "6D00"))

    def test_a_card_that_answers_is_recorded_as_it_answers(self) -> None:
        got = card_record.run(FakeCard())
        self.assertEqual(got["exchanges"][1]["response"], "70696E679000")
        self.assertEqual(got["exchanges"][1]["sw"], "9000")

    def test_the_file_names_the_card_and_the_way_to_it(self) -> None:
        record = card_record.transcript({"atr": "3B00", "exchanges": []}, "a reader", "a-place", "a-lane")
        self.assertEqual(record["card"]["atr"], "3B00")
        self.assertEqual((record["card"]["reader"], record["card"]["place"], record["card"]["lease"]),
                         ("a reader", "a-place", "a-lane"))
        self.assertEqual(record["exchanges"], [])


class TheRealCard(unittest.TestCase):
    """The transcript of 2026-12-10: a J3R180 with the MemoryCard applet in a Gemalto PC Twin."""

    def test_the_script_is_what_was_sent_and_the_card_answered(self) -> None:
        record = json.loads((Path(__file__).resolve().parent / "fixtures" / "card-j3r180-50920920.json").read_text())
        self.assertEqual([e["request"] for e in record["exchanges"]], [bytes(c).hex().upper() for _, c in card_record.SCRIPT])
        self.assertEqual([e["sw"] for e in record["exchanges"]], ["9000", "9000"])
        public = record["exchanges"][1]["response"]
        # a real card answers the 65 bytes alone; the status word is the driver's, not in the data
        self.assertEqual((len(public), public[:2]), (130, "04"))
        self.assertEqual(record["exchanges"][0]["response"], "")

    def test_the_atri_of_that_reader_is_pinned(self) -> None:
        record = json.loads((Path(__file__).resolve().parent / "fixtures" / "card-j3r180-50920920.json").read_text())
        self.assertEqual(record["card"]["atr"], "3BD518FF8191FE1FC38073C821100A")
        self.assertEqual(record["card"]["cplc_registry_key"], "50920920/6782")


if __name__ == "__main__":
    unittest.main(verbosity=2)
