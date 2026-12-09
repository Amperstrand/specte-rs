#!/usr/bin/env python3
"""Known-answer tests for what an input screen holds when it is entered.

  .venv/bin/python tools/specgen/test_input_screens.py

An input screen of the legacy is a new one every time it is entered from another screen, and
starts from its suggestion (`InputScreen.__init__`, src/gui/screens/input.py:109-135). The
passphrase screen and the one for the name of a key have none. The rows that enter the screens
start the entry empty (#84, points 2 and 3): what was typed on an earlier visit is neither shown
nor used, as it is not in the legacy (`InputScreen.cb`, :177-187).
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "python"))

from specter_harness.spec import SpecModel, load_spec  # noqa: E402


def click(label):
    return {"do": "click", "label": label}


def text(value):
    return {"do": "text", "value": value}


def entered_by(spec, state):
    return [t for t in spec["transitions"] if t.get("to") == state]


def variable_of_the_text_row(spec, state):
    rows = [t for t in spec["transitions"] if t["from"] == state and t.get("do") == "text"]
    assert len(rows) == 1, (state, rows)
    return next(iter(rows[0]["set"]))


class AnInputScreenStartsEmptyAtEveryEntry(unittest.TestCase):
    def setUp(self):
        self.spec = load_spec()

    def test_the_passphrase_screen(self):
        model = SpecModel(self.spec, start="settings")
        model.act(click("Enter passphrase"))
        self.assertEqual((model.state, model.vars["passphrase"]), ("input.passphrase", ""))
        model.act(text("correct horse"))
        self.assertEqual(model.vars["passphrase"], "correct horse")
        self.assertEqual(model.act(click("Done"))["state"], "settings")
        model.act(click("Enter passphrase"))
        self.assertEqual((model.state, model.vars["passphrase"]), ("input.passphrase", ""))

    def test_a_name_left_with_back_renames_nothing_later(self):
        def to_the_name_screen(model):
            model.act(click("Default"))
            model.act(click("Settings"))
            self.assertEqual(model.state, "wallet.menu")
            model.act(click("Change the name"))
            self.assertEqual(model.state, "wallet.rename")

        model = SpecModel(self.spec, start="wallets.list", variables={"wallets": ["Default"]})
        to_the_name_screen(model)
        self.assertEqual(model.vars["wallet.name"], "Default")
        model.act(text("First"))
        self.assertEqual(model.vars["rename_text"], "First")
        self.assertEqual(model.act(click("Back"))["state"], "wallets.list")
        to_the_name_screen(model)
        self.assertEqual(model.vars["rename_text"], "")
        self.assertEqual(model.act(click("Done"))["state"], "wallets.list")
        self.assertEqual(model.vars["wallet.name"], "Default")

    def test_the_name_of_a_new_wallet_is_read_after_the_screen_is_left(self):
        # the variable is the name the confirm screen shows: it starts empty and is not touched again
        model = SpecModel(self.spec, start="xpubs.create_wallet")
        model.act(click("Native Segwit"))
        self.assertEqual((model.state, model.vars["new wallet name"]), ("wallet.name_input", ""))
        model.act(text("Savings"))
        self.assertEqual(model.vars["new wallet name"], "Savings")
        # The Done of that screen is a row no model takes today: its guard names the variable with
        # its spaces (#124)


class EveryRowThatEntersAnInputScreenStartsItsEntryEmpty(unittest.TestCase):
    """The rule, read from the flow tables: a row added later is judged with the others."""

    def test_the_screens_entered_from_another_screen(self):
        spec = load_spec()
        # mnemonic.recover is an input screen too: its two ways out that leave it empty are its
        # Done and the "Yes, leave" of the modal over it, which both set `recover_text` to ""
        for state in ("input.passphrase", "storage.name", "wallet.rename", "wallet.name_input"):
            self.assertEqual(spec["states"][state].get("screen"), "input", state)
            variable = variable_of_the_text_row(spec, state)
            rows = entered_by(spec, state)
            self.assertGreaterEqual(len(rows), 1, state)
            for row in rows:
                with self.subTest(state=state, row=[row.get(k) for k in ("from", "do", "arg")]):
                    self.assertEqual(row.get("set", {}).get(variable), "", "the entry does not start empty")
        leaving = {(t["from"], t.get("arg")): t for t in spec["transitions"] if t["from"] in ("mnemonic.recover", "modal.mnemonic_exit")}
        for at in (("mnemonic.recover", "\uf00c Done"), ("modal.mnemonic_exit", "Yes, leave")):
            self.assertEqual(leaving[at].get("set", {}).get("recover_text"), "", at)


if __name__ == "__main__":
    unittest.main(verbosity=2)
