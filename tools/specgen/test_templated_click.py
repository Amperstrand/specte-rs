#!/usr/bin/env python3
"""Known-answer tests for what a click takes when the row it takes has a template for its label.

  .venv/bin/python tools/specgen/test_templated_click.py

Two tests of the Rust model (rust/model/src/lib.rs), step for step:
`a_click_on_an_entry_of_a_templated_menu_is_that_entry` and
`a_click_that_names_no_button_of_the_screen_is_refused`: a row whose argument is `{{item}}`,
`{{wallet name}}`, `{{format}}`, `{{type}}`, `{{key}}`, `{{media}}`,
`Switch network ({{network_short}})` or `{{network item}}` is taken by a click on a
button the screen shows, and carries what that button carries; a label the screen does not
show is refused and changes nothing.

The refusals are what the spec model did not have (#67): a generic placeholder took any
label, and any label that began with "Switch network" took the row of the network switch.
"""
from __future__ import annotations

import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "python"))

from specter_harness.spec import (  # noqa: E402
    SpecError, SpecModel, load_spec, menu_buttons, normalize_label, plain,
)

BACK = "\uf053 Back"


def click(label):
    return {"do": "click", "label": label}


def shown(model):
    """The labels of the screen as a tap sends them: plain, one line each."""
    return [plain(str(b["text"])) for b in model.snapshot()["buttons"]]


class AClickOnAnEntryOfATemplatedMenuIsThatEntry(unittest.TestCase):
    def setUp(self):
        self.spec = load_spec()

    def test_the_wallet_clicked_is_the_one_opened(self):
        # spec/flows/wallets.json: wallets.list -> wallet.address, `{{wallet name}}`,
        # wallet.name: "$label"
        model = SpecModel(self.spec, start="wallets.list", variables={"wallets": ["Default", "Savings"]})
        screen = model.act(click("Savings"))
        self.assertEqual((screen["state"], model.vars["wallet.name"]), ("wallet.address", "Savings"))

    def test_the_item_clicked_is_the_item_and_its_count_of_words(self):
        # spec/flows/keys.json: bip85.menu -> numeric.bip85_index, `{{item}}`, bip85.item: "$value"
        model = SpecModel(self.spec, start="bip85.menu")
        screen = model.act(click("24-word mnemonic"))
        self.assertEqual(screen["state"], "numeric.bip85_index")
        self.assertEqual((model.vars["bip85.item"], model.vars["n"]), (2, 24))

    def test_the_format_clicked(self):
        model = SpecModel(self.spec, start="menu.mnemonic_qr_format")
        self.assertEqual(model.act(click("Plaintext"))["state"], "qr.mnemonic")
        model = SpecModel(self.spec, start="menu.sd_qr_format")
        self.assertEqual(model.act(click("Legacy BCUR"))["state"], "alert.tx_signed")

    def test_the_network_switch_by_its_label_and_a_network_by_its_name(self):
        model = SpecModel(self.spec, start="menu.main")
        model.act(click("Settings"))
        model.act(click("Switch network (Mainnet)"))
        self.assertEqual(model.state, "settings.network")
        screen = model.act(click("Testnet"))
        self.assertEqual((screen["state"], model.vars["network"]), ("settings", "test"))
        self.assertEqual(model.act(click("Switch network (Testnet)"))["state"], "settings.network")

    def test_the_wallet_that_is_watched_only(self):
        model = SpecModel(self.spec, start="wallets.list", variables={"wallets": ["Default", "Savings (watch-only)"]})
        screen = model.act(click("Savings (watch-only)"))
        self.assertEqual((screen["state"], model.vars["wallet.name"]), ("wallet.address", "Savings (watch-only)"))

    def test_the_back_button_of_the_menu(self):
        model = SpecModel(self.spec, start="bip85.menu")
        self.assertEqual(model.act(click(BACK))["state"], "menu.main")

    def test_the_medium_the_type_and_the_derivation(self):
        model = SpecModel(self.spec, start="storage.media")
        screen = model.act(click("Internal flash"))
        self.assertEqual((screen["state"], model.vars["media"]), ("storage.name", "flash"))
        model = SpecModel(self.spec, start="xpubs.create_wallet")
        screen = model.act(click("Native Segwit"))
        self.assertEqual((screen["state"], model.vars["wallet.type"]), ("wallet.name_input", "Native Segwit"))
        model = SpecModel(self.spec, start="xpubs.menu_more")
        screen = model.act(click("Single Native Segwit\nm/84h/0h/0h"))
        self.assertEqual((screen["state"], model.vars["derivation"]), ("xpub.show", "m/84h/{{coin}}h/{{account}}h"))

    def test_a_label_drawn_in_the_colours_of_lvgl_is_named_as_the_screen_shows_it(self):
        spec = copy.deepcopy(self.spec)
        entries = [it for it in spec["menus"]["menus"]["bip85.menu"]["items"] if it.get("label") == "12-word mnemonic"]
        self.assertEqual(len(entries), 1)
        entries[0]["label"] = "#708092 12-word mnemonic #"
        model = SpecModel(spec, start="bip85.menu")
        screen = model.act(click("12-word mnemonic"))
        self.assertEqual((screen["state"], model.vars["n"]), ("numeric.bip85_index", 12))


class ALabelTheScreenDoesNotShowIsRefused(unittest.TestCase):
    """A tap lands on a button that is drawn (#67, as #52 asked of the Rust model)."""

    def setUp(self):
        self.spec = load_spec()

    def refused(self, start, label, **variables):
        model = SpecModel(self.spec, start=start, variables=variables)
        self.assertNotIn(plain(label), shown(model))
        before = copy.deepcopy(model.vars)
        steps, seq = len(model.trace), model.seq
        with self.assertRaises(SpecError) as raised:
            model.act(click(label))
        self.assertEqual(str(raised.exception), f"no transition for {click(label)!r} in state {start!r}")
        self.assertEqual((model.state, len(model.trace), model.seq), (start, steps, seq))
        self.assertEqual(model.vars, before)

    def test_an_item_the_menu_does_not_list(self):
        self.refused("bip85.menu", "No such entropy")
        self.refused("bip85.menu", "Hardware wallet")

    def test_the_prefix_of_a_label_is_not_the_label(self):
        # the probe of #67: "12-word" is the beginning of the label of an entry, not a label
        self.refused("bip85.menu", "12-word")

    def test_a_wallet_that_is_not_on_the_device(self):
        self.refused("wallets.list", "No such wallet", wallets=["Default", "Savings"])

    def test_a_wallet_without_what_the_list_adds_to_its_name(self):
        # the list shows "Savings (watch-only)": "Savings" names no button of it
        self.refused("wallets.list", "Savings", wallets=["Default", "Savings (watch-only)"])

    def test_the_switch_of_another_network(self):
        # on main the screen says "Switch network (Mainnet)"; the row took any "Switch network ..." before
        for label in ("Switch network (Testnet)", "Switch network (Nowhere)", "Switch network", "Switch network to Nowhere"):
            with self.subTest(label=label):
                self.refused("settings", label)

    def test_a_name_that_is_no_network(self):
        self.refused("settings.network", "No such network")

    def test_a_type_the_screen_does_not_offer(self):
        # the screen offers Native Segwit, Nested Segwit, Legacy and Taproot
        self.refused("xpubs.create_wallet", "Multisig")

    def test_a_format_the_menu_does_not_offer(self):
        self.refused("menu.mnemonic_qr_format", "No such format")

    def test_the_rows_that_compare_with_a_variable(self):
        # `{{keystore.load_button}}` and `{{keystore.storage_button}}` of menu.init
        self.refused("menu.init", "No such key button")

    def test_a_button_whose_variable_is_missing_or_not_text_names_nothing(self):
        # the Rust model reads a variable it has not as "" (`str_var`), and one that is not a
        # string the same way: no KeyError, no TypeError, no button
        model = SpecModel(self.spec, start="menu.init")
        del model.vars["keystore.load_button"]
        with self.assertRaises(SpecError):
            model.act(click("No such key button"))
        self.assertEqual(model.state, "menu.init")
        model.vars["keystore.load_button"] = 5
        with self.assertRaises(SpecError):
            model.act(click("No such key button"))
        self.assertEqual(model.state, "menu.init")

    def test_the_value_of_a_label_that_names_no_button_is_none(self):
        # `_menu_value` gave the label itself where no button was named: the replay died on it
        model = SpecModel(self.spec, start="bip85.menu")
        self.assertIsNone(model._menu_value("Hardware wallet"))
        self.assertEqual(model._menu_value("24-word mnemonic"), 2)


class TwoLabelsThatDifferInWhitespaceAloneAreTheSameLabel(unittest.TestCase):
    """`normalize_label`, as the Rust model has it: symbols and whitespace removed."""

    def test_a_tap_without_the_spaces_names_the_button(self):
        model = SpecModel(load_spec(), start="bip85.menu")
        self.assertEqual(model.act(click("12-wordmnemonic"))["state"], "numeric.bip85_index")
        self.assertEqual(model.vars["n"], 12)

    def test_the_network_switch(self):
        model = SpecModel(load_spec(), start="menu.main")
        model.act(click("Settings"))
        self.assertEqual(model.act(click("Switchnetwork (Mainnet)"))["state"], "settings.network")

    def test_known_answers(self):
        cases = [
            ("Savings", "Savings"),
            ("\uf053 Back", "Back"),
            ("  two   lines\n ", "twolines"),
            ("#708092 12-word mnemonic #", "#70809212-wordmnemonic#"),
            ("\uf053\uf054", "\uf053\uf054"),  # symbols only: the label stays, so left and right stay apart
            (" \x1c ", "\x1c"),  # U+001C to U+001F are whitespace for Python, not for the Rust model
            (None, ""),
        ]
        for label, wanted in cases:
            with self.subTest(label=label):
                self.assertEqual(normalize_label(label), wanted)


class PlainText(unittest.TestCase):
    """`plain`, as the Rust model has it: known answers, with the labels the LVGL markup writes."""

    def test_symbols_recolour_marks_and_whitespace(self):
        cases = [
            ("Savings", "Savings"),
            ("\uf053 Back", "Back"),
            ("  two   lines\n ", "two lines"),
            ("#708092 12-word mnemonic #", "12-word mnemonic"),
            ("#ff0000 \uf053 Back#", "Back"),
            ("#12 Wallet #1", "12 Wallet 1"),  # every # goes, with the six hex digits behind it when there are six
            ("C-#", "C-"),
            ("\uf053\uf054", ""),  # symbols only: nothing to show
            ("\x1c a\x1fb ", "\x1c a\x1fb"),  # the whitespace is the whitespace of the Rust model here too
        ]
        for text, wanted in cases:
            with self.subTest(text=text):
                self.assertEqual(plain(text), wanted)

    def test_the_markup_leaves_the_comparable_form_of_a_button_as_its_plain_text(self):
        # what `button_named` compares: the label of the screen, plain and normalized, to the label of the tap
        self.assertEqual(normalize_label(plain("#708092 12-word mnemonic #")), normalize_label("12-word mnemonic"))
        menu = load_spec()["menus"]["menus"]["bip85.menu"]
        back = menu_buttons(menu, {})[-1]
        self.assertEqual(plain(back["text"]), "Back")


if __name__ == "__main__":
    unittest.main(verbosity=2)
