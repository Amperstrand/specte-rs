#!/usr/bin/env python3
"""Known-answer tests for what an input screen holds when it is entered.

  .venv/bin/python tools/specgen/test_input_screens.py

An input screen of the legacy is a new one every time it is entered from another screen, and
starts from its suggestion (`InputScreen.__init__`, src/gui/screens/input.py:109-135): the new
name of a wallet from the wallet's own name, the name of a new wallet from one the app suggests,
the name of a seed from the first word of the mnemonic; only the passphrase screen has none. The
model has no suggestion to show for any of them. The rows that enter the screens start the entry
empty (#84, points 2 and 3), so what was typed on an earlier visit is neither shown nor used; and
the rows that leave the passphrase screen empty it, as the legacy does at Done and at Back
(`InputScreen.cb`, :178-188).
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "python"))

from specter_harness.spec import SpecModel, load_spec  # noqa: E402

INPUT_SCREENS = ("input.passphrase", "storage.name", "wallet.rename", "wallet.name_input")


def click(label):
    return {"do": "click", "label": label}


def text(value):
    return {"do": "text", "value": value}


def entered_by(spec, state):
    return [t for t in spec["transitions"] if t.get("to") == state]


def leaving(spec, state):
    return [t for t in spec["transitions"] if t["from"] == state and t.get("to") != "$self"]


def variable_of_the_text_row(spec, state):
    """The variable the `text` row of a state fills: the one it sets to `$text`."""
    rows = [t for t in spec["transitions"] if t["from"] == state and t.get("do") == "text"]
    assert len(rows) == 1, (state, rows)
    (variable,) = [k for k, v in rows[0]["set"].items() if v == "$text"]
    return variable


class AnInputScreenStartsEmptyAtEveryEntry(unittest.TestCase):
    """A fresh model holds every variable empty, so each entry row is taken with a stale entry
    behind it, as an earlier visit leaves it."""

    def setUp(self):
        self.spec = load_spec()

    def test_the_passphrase_screen(self):
        # typed, then Done; typed again, and left with Back: what was typed does not outlive the
        # screen, and entered again the screen is empty
        model = SpecModel(self.spec, start="settings")
        model.vars["passphrase"] = "Earlier"
        for leaving_by in ("Done", "Back"):
            model.act(click("Enter passphrase"))
            self.assertEqual((model.state, model.vars["passphrase"]), ("input.passphrase", ""), leaving_by)
            model.act(text("correct horse"))
            self.assertEqual(model.vars["passphrase"], "correct horse")
            self.assertEqual(model.act(click(leaving_by))["state"], "settings")
            self.assertEqual(model.vars["passphrase"], "", leaving_by)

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

    def test_the_name_of_a_new_wallet_starts_empty_and_keeps_what_is_typed(self):
        # The Done of that screen is taken once a name is typed, and reads the name whole: the
        # variable has no space in its name (#124)
        model = SpecModel(self.spec, start="xpubs.create_wallet")
        model.vars["new_wallet_name"] = "Earlier"
        model.act(click("Native Segwit"))
        self.assertEqual((model.state, model.vars["new_wallet_name"]), ("wallet.name_input", ""))
        model.act(text("Savings"))
        self.assertEqual(model.vars["new_wallet_name"], "Savings")
        self.assertEqual(model.act({"do": "key", "value": "\uf00c Done"})["title"], 'Add wallet "Savings"?')

    def test_the_name_of_a_seed_by_the_row_of_the_medium(self):
        model = SpecModel(self.spec, start="storage.media")
        model.vars["seed name"] = "Earlier"
        model.act(click("Internal flash"))
        self.assertEqual((model.state, model.vars["seed name"]), ("storage.name", ""))
        model.act(text("first"))
        self.assertEqual(model.vars["seed name"], "first")
        self.assertNotEqual(model.act(click("Back"))["state"], "storage.name")

    def test_the_name_of_a_seed_by_the_row_of_the_storage_on_flash(self):
        # the storage on flash offers "Save key" once a mnemonic is loaded and it is the storage
        model = SpecModel(self.spec, start="storage.flash", variables={"mnemonic_loaded": True})
        model.vars["keystore.storage_button"] = "Flash storage"
        model.vars["seed name"] = "Earlier"
        model.act(click("Save key"))
        self.assertEqual((model.state, model.vars["seed name"]), ("storage.name", ""))

    def test_the_name_of_a_wallet_by_the_row_a_tap_on_its_name_takes(self):
        # a tap on the name of the wallet, at the top of its screen: the row whose argument is
        # `title`. This model takes it, the Rust one does not
        model = SpecModel(self.spec, start="wallets.list", variables={"wallets": ["Default"]})
        model.act(click("Default"))
        self.assertEqual(model.state, "wallet.address")
        model.vars["rename_text"] = "Earlier"
        model.act(click("title"))
        self.assertEqual((model.state, model.vars["rename_text"]), ("wallet.rename", ""))


class TheRowsOfTheFlowTables(unittest.TestCase):
    """The rule, read from the flow tables: a row added later is judged with the others."""

    def test_every_row_that_enters_an_input_screen_starts_the_entry_empty(self):
        spec = load_spec()
        for state in INPUT_SCREENS:
            self.assertEqual(spec["states"][state].get("screen"), "input", state)
            variable = variable_of_the_text_row(spec, state)
            rows = entered_by(spec, state)
            self.assertGreaterEqual(len(rows), 1, state)
            for row in rows:
                with self.subTest(state=state, row=[row.get(k) for k in ("from", "do", "arg")]):
                    self.assertEqual(row.get("set", {}).get(variable), "", "the entry does not start empty")

    def test_the_passphrase_does_not_outlive_its_screen(self):
        spec = load_spec()
        rows = leaving(spec, "input.passphrase")
        self.assertEqual(sorted(r["arg"] for r in rows), ["\uf00c Done", "\uf053 Back"])
        for row in rows:
            with self.subTest(arg=row["arg"]):
                self.assertEqual(row["set"].get("passphrase"), "", "the passphrase is kept after the screen")


class TheMnemonicScreenIsLeftEmptyByBothOfItsWaysOut(unittest.TestCase):
    """`mnemonic.recover` is another screen (`mnemonic_recover`), shown over by a modal: "No, stay
    here" must keep what was typed, so the entry is emptied where the screen is left."""

    def test_done_and_yes_leave(self):
        spec = load_spec()
        for state, arg in (("mnemonic.recover", "\uf00c Done"), ("modal.mnemonic_exit", "Yes, leave")):
            with self.subTest(state=state):
                (row,) = [t for t in spec["transitions"] if t["from"] == state and t.get("arg") == arg]
                self.assertEqual(row["set"].get("recover_text"), "")


if __name__ == "__main__":
    unittest.main(verbosity=2)
