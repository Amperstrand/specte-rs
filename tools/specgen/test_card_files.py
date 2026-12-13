#!/usr/bin/env python3
"""Known-answer tests for SD card saved files and sd.select_file in the spec model (#321, class E).

  .venv/bin/python tools/specgen/test_card_files.py
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "python"))

from specter_harness.spec import SpecModel, load_spec

SPEC = load_spec()


def click(label: str, flags: dict | None = None) -> dict:
    action = {"do": "click", "label": label}
    if flags:
        action["flags"] = flags
    return action


def button_pairs(snap: dict) -> list[tuple[str, object]]:
    return [(b["text"], b.get("value")) for b in snap["buttons"]]


class CardFilesTests(unittest.TestCase):
    def test_empty_card_shows_alert(self):
        m = SpecModel(SPEC, start="menu.main", variables={"mnemonic_loaded": True})
        snap = m.act(click("Open SD card file"))
        self.assertEqual(snap["state"], "alert.sd_no_files")
        self.assertEqual(snap["title"], "Host error")
        self.assertEqual([b["text"] for b in snap["buttons"]], ["OK"])

    def test_saved_mnemonic_lists_in_select_file_and_cancel_returns(self):
        m = SpecModel(SPEC, start="prompt.mnemonic_sd_warning", variables={"mnemonic_loaded": True})
        m.stack = ["menu.main"]
        saved = m.act(click("Confirm"))
        self.assertEqual(saved["state"], "alert.mnemonic_saved")
        self.assertEqual(m.vars.get("card files"), ["abandon.txt"])
        back_menu = m.act(click("Back"))
        self.assertEqual(back_menu["state"], "menu.main")
        listed = m.act(click("Open SD card file"))
        self.assertEqual(listed["state"], "sd.select_file")
        self.assertEqual(listed["template"], "menu")
        self.assertEqual(listed["screen"], "Menu")
        self.assertEqual(listed["title"], "Select a file")
        self.assertEqual(listed["message"], None)
        self.assertEqual(
            listed["labels"],
            [".PSBT FILES - NO FILES", ".TXT FILES", ".JSON FILES - NO FILES"],
        )
        self.assertEqual(
            button_pairs(listed),
            [("abandon.txt", "/sd/abandon.txt"), ("Cancel", None)],
        )
        back = m.act(click("Cancel"))
        self.assertEqual(back["state"], "menu.main")

    def test_overwrite_prompt_does_not_add_file_before_confirm(self):
        m = SpecModel(SPEC, start="prompt.mnemonic_sd_warning", variables={"mnemonic_loaded": True})
        m.stack = ["menu.main"]
        prompt = m.act(click("Confirm", flags={"file_exists": True}))
        self.assertEqual(prompt["state"], "prompt.mnemonic_overwrite_sd")
        self.assertFalse(m.vars.get("card files"))
        saved = m.act(click("Confirm"))
        self.assertEqual(saved["state"], "alert.mnemonic_saved")
        self.assertEqual(m.vars.get("card files"), ["abandon.txt"])

    def test_sd_absent_wins_even_with_saved_files(self):
        m = SpecModel(
            SPEC,
            start="menu.main",
            variables={"mnemonic_loaded": True, "card files": ["abandon.txt"]},
        )
        err = m.act(click("Open SD card file", flags={"sd_absent": True}))
        self.assertEqual(err["state"], "error")
        self.assertEqual(err["title"], "Host error")
        self.assertEqual(err["message"], "SD card is not inserted")

    def test_wallet_export_lists_under_json_section(self):
        m = SpecModel(
            SPEC,
            start="wallet.export",
            variables={"mnemonic_loaded": True, "wallet.name": "Savings"},
        )
        m.stack = ["menu.main", "wallet.address", "wallet.settings"]
        saved = m.act(click("Save to SD card"))
        self.assertEqual(saved["state"], "alert.wallet_exported")
        self.assertEqual(m.vars.get("card files"), ["Savings.json"])
        m.state = "menu.main"
        m.stack = []
        listed = m.act(click("Open SD card file"))
        self.assertEqual(listed["state"], "sd.select_file")
        self.assertEqual(
            listed["labels"],
            [".PSBT FILES - NO FILES", ".TXT FILES - NO FILES", ".JSON FILES"],
        )
        self.assertEqual(
            button_pairs(listed),
            [("Savings.json", "/sd/Savings.json"), ("Cancel", None)],
        )

    def test_coldcard_range_records_every_account_file_sorted(self):
        m = SpecModel(
            SPEC,
            start="xpubs.save_format",
            variables={
                "mnemonic_loaded": True,
                "xpubs.export": "range",
                "from_account": 0,
                "to_account": 2,
            },
        )
        m.stack = ["menu.main"]
        saved = m.act(click("Cold Card (json)"))
        self.assertEqual(saved["state"], "alert.xpubs_saved_all_cc")
        self.assertEqual(
            m.vars.get("card files"),
            [
                "ckcc-73c5da0a-0-all.json",
                "ckcc-73c5da0a-1-all.json",
                "ckcc-73c5da0a-2-all.json",
            ],
        )

    def test_long_filename_is_truncated_on_label_only(self):
        long_name = "bip85-73c5da0a-mnemonic-24-1234567890.txt"
        self.assertGreater(len(long_name), 33)
        m = SpecModel(
            SPEC,
            start="menu.main",
            variables={"mnemonic_loaded": True, "card files": [long_name]},
        )
        listed = m.act(click("Open SD card file"))
        self.assertEqual(listed["state"], "sd.select_file")
        expected_label = long_name[:18] + "..." + long_name[-12:]
        self.assertEqual(
            button_pairs(listed),
            [(expected_label, f"/sd/{long_name}"), ("Cancel", None)],
        )

    def test_import_source_stays_on_sd_no_files(self):
        m = SpecModel(
            SPEC,
            start="import.source",
            variables={"card files": ["abandon.txt"]},
        )
        snap = m.act(click("Open SD card file"))
        self.assertEqual(snap["state"], "alert.sd_no_files")

    def test_multiple_extensions_sorted_in_sections(self):
        m = SpecModel(
            SPEC,
            start="menu.main",
            variables={
                "mnemonic_loaded": True,
                "card files": [
                    "zeta.txt",
                    "alpha.psbt",
                    "abandon.txt",
                    "wallet.json",
                    "ignored.bin",
                ],
            },
        )
        listed = m.act(click("Open SD card file"))
        self.assertEqual(listed["state"], "sd.select_file")
        self.assertEqual(listed["labels"], [".PSBT FILES", ".TXT FILES", ".JSON FILES"])
        self.assertEqual(
            button_pairs(listed),
            [
                ("alpha.psbt", "/sd/alpha.psbt"),
                ("abandon.txt", "/sd/abandon.txt"),
                ("zeta.txt", "/sd/zeta.txt"),
                ("wallet.json", "/sd/wallet.json"),
                ("Cancel", None),
            ],
        )


if __name__ == "__main__":
    unittest.main()
