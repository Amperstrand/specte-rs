#!/usr/bin/env python3
"""Known-answer tests for the bound of the legacy at 2^31 on its numeric screens (#197).

  .venv/bin/python tools/specgen/test_numeric_bounds.py

The legacy refuses an account number and an index of BIP-85 from 2^31 on, each where its app
raises: one account on Done of the screen of the number (src/apps/xpubs/xpubs.py:94-95), a
range on "Select a format", by either format and by Back (:170-173), an index of BIP-85 before
a derivation is shown (src/apps/bip85.py:100, :107-108, :146, :150, :166-167). The flows have
rows for the three since #197.

What each test holds, through the spec model: the screen that follows Done on every numeric
screen, for the last number below the bound and for three above it; that the refusal is the
alert of the legacy, right after Done, with nothing shown in between; what the guards say at
the bound; and that the count of bytes is read alone, not with the digits of the index before
it. `rust/model/tests/numeric_bounds.rs` walks the same table through the Rust model. The paths
recorded on the legacy simulator are the stories `xpubs.account_too_large`,
`xpubs.range_too_large` and `bip85.index_too_large` of spec/stories/legacy_v1.json, which run
on every executor.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "python"))

from specter_harness.spec import SpecModel, eval_expr, load_spec  # noqa: E402

OK_KEY = {"do": "key", "value": "\uf00c"}
BACK = "\uf053 Back"
TOO_LARGE = 2147483648
LAST_TAKEN = "2147483647"
# the bound itself, one that would lose its 33rd bit to a cut to 32 bits, and one of 20 digits
REFUSED = ("2147483648", "4294967297", "99999999999999999999")
# the entries of the menu of BIP-85, and where an index below the bound lands
ENTRIES = (
    ("12-word mnemonic", "bip85.mnemonic"),
    ("18-word mnemonic", "bip85.mnemonic"),
    ("24-word mnemonic", "bip85.mnemonic"),
    ("WIF key (single private key)", "bip85.wif"),
    ("Master private key (xprv)", "bip85.xprv"),
    ("Raw entropy (16-64 bytes)", "bip85.entropy"),
)
ACCOUNT = ["Master public keys", "Change account number"]
RANGE = ["Master public keys", "Export multiple accounts"]


def click(label):
    return {"do": "click", "label": label}


def digits(value):
    return {"do": "digits", "value": value}


def device_with_a_key():
    """A model at the main menu of a device that holds the key the stories make."""
    model = SpecModel(load_spec(), start="boot", variables={"network": "regtest", "test_mnemonic": True})
    model.act_pin("1234")
    model.act_pin("1234")
    model.act(click("Generate new key"))
    model.act(click("\uf00c Done"))
    assert (model.state, model.stack) == ("menu.main", []), (model.state, model.stack)
    return model


def on_numeric_screen(way, screen):
    """A model with its key, on the numeric screen that `way` leads to from the main menu."""
    model = device_with_a_key()
    for label in way:
        model.act(click(label))
    assert model.state == screen, model.state
    return model


def enter(model, entry):
    """An entry typed on a numeric screen, then its key of Done."""
    model.act(digits(entry))
    model.act(OK_KEY)


def texts(snapshot):
    """The title, the message and the buttons of a screen."""
    return (snapshot["title"], snapshot["message"], [b["text"] for b in snapshot["buttons"]])


def follows_done(model, at, state):
    """Done was pressed with `at` screens in the trace: the next screen is `state`, alone."""
    assert len(model.trace) == at + 1, "the alert is the screen that follows Done, and nothing was shown in between"
    assert (model.trace[at]["state"], model.state) == (state, state), (model.trace[at]["state"], model.state)


TOO_LARGE_SHOWN = ("Application error", "Account number too large", ["OK"])


class OneAccount(unittest.TestCase):
    def test_the_last_account_below_the_bound_is_taken(self):
        model = on_numeric_screen(ACCOUNT, "numeric.account")
        enter(model, LAST_TAKEN)
        self.assertEqual(model.state, "xpubs.menu")
        self.assertEqual(model.snapshot()["note"], "Current account number: 2147483647")

    def test_an_account_from_2_to_the_31_on_is_refused_right_after_done(self):
        for entry in REFUSED:
            with self.subTest(entry=entry):
                model = on_numeric_screen(ACCOUNT, "numeric.account")
                model.act(digits(entry))
                at = len(model.trace)
                model.act(OK_KEY)
                follows_done(model, at, "alert.account_too_large")
                self.assertEqual(texts(model.snapshot()), TOO_LARGE_SHOWN)
                # OK returns to the main menu, and the account is the one of a device that
                # never changed it: the menu of the keys opens without the alert
                model.act(click("OK"))
                self.assertEqual((model.state, model.stack), ("menu.main", []))
                model.act(click("Master public keys"))
                self.assertEqual(model.state, "xpubs.menu")
                self.assertEqual(model.snapshot()["note"], "Current account number: 0")


class ARange(unittest.TestCase):
    def test_a_range_is_refused_on_select_a_format_by_either_format_and_by_back(self):
        too = str(TOO_LARGE)
        for start, end, choice in (
            ("", too, "Cold Card (json)"),
            ("", too, "Specter-DIY (plaintext)"),
            ("", too, BACK),
            (too, "", BACK),
            (too, LAST_TAKEN, "Cold Card (json)"),
            (LAST_TAKEN, "4294967297", "Specter-DIY (plaintext)"),
            ("4294967297", "1", "Cold Card (json)"),
            ("99999999999999999999", "1", "Specter-DIY (plaintext)"),
            ("1", "99999999999999999999", BACK),
        ):
            with self.subTest(start=start, end=end, choice=choice):
                model = on_numeric_screen(RANGE, "numeric.account_start")
                enter(model, start)
                self.assertEqual(model.state, "numeric.account_end")
                enter(model, end)
                # the two screens of the range raise nothing: the refusal comes on "Select a format"
                self.assertEqual(model.state, "xpubs.save_format")
                shown = model.act(click(choice))
                self.assertEqual(model.state, "alert.account_too_large")
                self.assertEqual(texts(shown), TOO_LARGE_SHOWN)
                model.act(click("OK"))
                self.assertEqual((model.state, model.stack), ("menu.main", []))

    def test_the_last_range_below_the_bound_is_not_refused(self):
        model = on_numeric_screen(RANGE, "numeric.account_start")
        enter(model, "0")
        enter(model, LAST_TAKEN)
        self.assertEqual(model.state, "xpubs.save_format")
        shown = model.act(click("Cold Card (json)"))
        # the range is walked to its last account: the alert of the files of the Cold Card
        self.assertEqual((model.state, shown["title"]), ("alert.xpubs_saved_all_cc", "Success!"))

    def test_the_export_of_one_account_reads_neither_account_of_a_range(self):
        model = on_numeric_screen(RANGE, "numeric.account_start")
        enter(model, str(TOO_LARGE))
        enter(model, "")
        model.act(click(BACK))
        self.assertEqual(model.state, "alert.account_too_large")
        model.act(click("OK"))
        self.assertEqual(model.state, "menu.main")
        for label in ["Master public keys", "Export all keys for this account", "Cold Card (json)"]:
            shown = model.act(click(label))
        # the keys of the account of the device are saved, not refused
        self.assertEqual((model.state, shown["title"]), ("alert.xpub_saved", "Saved!"))


class AnIndexOfBip85(unittest.TestCase):
    def test_the_last_index_below_the_bound_is_derived(self):
        for entry, derived in ENTRIES:
            with self.subTest(entry=entry):
                way = ["Deterministic derivation (BIP-85)", entry]
                model = on_numeric_screen(way, "numeric.bip85_index")
                enter(model, LAST_TAKEN)
                if derived == "bip85.entropy":
                    # the legacy asks the count of bytes before it derives (bip85.py:152-162)
                    self.assertEqual(model.state, "numeric.bip85_bytes")
                    enter(model, "")
                self.assertEqual(model.state, derived)

    def test_an_index_from_2_to_the_31_on_is_refused_for_every_entry(self):
        for entry, derived in ENTRIES:
            way = ["Deterministic derivation (BIP-85)", entry]
            for index in REFUSED:
                with self.subTest(entry=entry, index=index):
                    model = on_numeric_screen(way, "numeric.bip85_index")
                    model.act(digits(index))
                    at = len(model.trace)
                    model.act(OK_KEY)
                    if derived == "bip85.entropy":
                        # the legacy asks the count of bytes before it derives (bip85.py:152-162)
                        follows_done(model, at, "numeric.bip85_bytes")
                        at = len(model.trace)
                        model.act(OK_KEY)
                    follows_done(model, at, "alert.bip85_index")
                    title, message, buttons = texts(model.snapshot())
                    self.assertEqual((title, buttons), ("Error!", ["OK"]))
                    self.assertTrue(message.startswith("Something unexpected happened..."), message)
                    self.assertIn("ValueError: Path elements must be less than 2^31", message)
                    model.act(click("OK"))
                    self.assertEqual((model.state, model.stack), ("menu.main", []))

    def test_the_count_of_bytes_is_checked_first(self):
        """With an index too large and a count outside 16 to 64, the alert is the one of the count."""
        way = ["Deterministic derivation (BIP-85)", "Raw entropy (16-64 bytes)"]
        model = on_numeric_screen(way, "numeric.bip85_index")
        enter(model, "2147483648")
        self.assertEqual(model.state, "numeric.bip85_bytes")
        enter(model, "15")
        self.assertEqual(model.state, "alert.bip85_bytes")
        self.assertEqual(texts(model.snapshot()), ("Application error", "Only 16-64 bytes can be generated with BIP-85", ["OK"]))

    def test_the_entry_of_the_index_is_emptied_on_the_way_to_the_count_of_bytes(self):
        """A count typed on the second screen is the count, never the index typed on the first one before it."""
        way = ["Deterministic derivation (BIP-85)", "Raw entropy (16-64 bytes)"]
        for index, count, lands in (
            ("", "32", "bip85.entropy"),
            ("1", "16", "bip85.entropy"),
            ("1", "32", "bip85.entropy"),
            ("1", "64", "bip85.entropy"),
            ("1", "65", "alert.bip85_bytes"),
            ("1", "15", "alert.bip85_bytes"),
        ):
            with self.subTest(index=index, count=count):
                model = on_numeric_screen(way, "numeric.bip85_index")
                enter(model, index)
                self.assertEqual((model.state, model.vars["account_input"]), ("numeric.bip85_bytes", ""))
                enter(model, count)
                self.assertEqual(model.state, lands)
                if lands == "bip85.entropy":
                    shown = model.snapshot()
                    self.assertEqual((shown["title"], shown["note"]), (f"Derived {count}-byte entropy", "index: " + (index or "0")))


class TheGuards(unittest.TestCase):
    """Every row to the two alerts has a guard, and it says no one below the bound and yes at it."""

    def rows(self, from_=None):
        spec = load_spec()
        return [t for t in spec["transitions"] if t.get("to") in ("alert.account_too_large", "alert.bip85_index") and (from_ is None or t["from"] == from_)]

    def test_the_bound_is_2_to_the_31_on_every_screen(self):
        rows = self.rows()
        self.assertEqual(len(rows), 8)
        for t in rows:
            number = {"xpubs.menu": "account", "xpubs.save_format": "from_account"}.get(t["from"], "index")
            for value, refuses in ((2147483647, False), (2147483648, True), (4294967297, True), (99999999999999999999, True)):
                with self.subTest(row=(t["from"], t.get("arg")), number=number, value=value):
                    variables = {"xpubs.export": "range", number: value}
                    self.assertEqual(eval_expr(t["when"], variables, {}), refuses)

    def test_one_row_three_rows_four_rows(self):
        def count(from_):
            return len(self.rows(from_))

        self.assertEqual((count("xpubs.menu"), count("xpubs.save_format"), len(self.rows())), (1, 3, 8))
        self.assertEqual(sorted(t["arg"] for t in self.rows("xpubs.save_format")), ["Cold Card (json)", "Specter-DIY (plaintext)", BACK])

    def test_a_range_reads_its_two_accounts_and_is_a_range_only(self):
        for t in self.rows("xpubs.save_format"):
            says = lambda **variables: eval_expr(t["when"], variables, {})  # noqa: E731
            with self.subTest(arg=t["arg"]):
                self.assertTrue(says(**{"xpubs.export": "range", "from_account": 0, "to_account": 2147483648}))
                self.assertTrue(says(**{"xpubs.export": "range", "from_account": 2147483648, "to_account": 0}))
                self.assertFalse(says(**{"xpubs.export": "range", "from_account": 0, "to_account": 0}))
                self.assertFalse(says(**{"xpubs.export": "account", "from_account": 2147483648, "to_account": 2147483648}))
                self.assertFalse(says(from_account=2147483648, to_account=2147483648))


if __name__ == "__main__":
    unittest.main(verbosity=2)
