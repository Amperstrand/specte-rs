#!/usr/bin/env python3
"""Known-answer test for the line of the policy on the screens of a wallet.

  .venv/bin/python tools/specgen/test_wallet_policy_line.py

On the legacy the line is a label of its own on three screens: the address of a wallet
(`add_label(wallet.policy)`, src/apps/wallets/screens.py:27), the screen that asks to add one
and the one with its details (`add_label("Policy: " + policy)`, :130). The simulator of the
legacy reports it among the labels of the screen. The spec model has no wallet, so the line
says what the spec records for the wallet the test mnemonic makes
(`test_mnemonic["wallet policy"]`), where no row says otherwise; and no other screen carries it.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "python"))

from specter_harness.spec import SpecModel, load_spec  # noqa: E402


def click(label):
    return {"do": "click", "label": label}


def labels(model):
    return model.snapshot()["labels"]


class TheLineOfThePolicy(unittest.TestCase):
    def setUp(self):
        self.spec = load_spec()
        self.policy = self.spec["story_meta"]["test_mnemonic"]["wallet policy"]["value"]

    def test_the_screens_that_carry_the_line_on_the_legacy(self):
        # the templates with a label row of the role `policy`, and the states that show them
        carriers = sorted(
            tid
            for tid, t in self.spec["screens"]["screens"].items()
            if any(w.get("type") == "label" and w.get("role") == "policy" for w in t.get("widgets", []))
        )
        self.assertEqual(carriers, ["wallet_address", "wallet_confirm", "wallet_info"])
        for state in ("wallet.address", "wallet.info", "wallet.confirm"):
            with self.subTest(state):
                model = SpecModel(self.spec, start=state)
                self.assertIn(self.spec["states"][state]["screen"], carriers)
                self.assertEqual([line for line in labels(model) if self.policy in line], [self.policy] if state == "wallet.address" else ["Policy: " + self.policy])

    def test_the_address_screen_from_the_list_of_wallets_and_its_details(self):
        model = SpecModel(self.spec, start="wallets.list", variables={"wallets": ["Default"]})
        self.assertFalse(any(self.policy in line for line in labels(model)))
        model.act(click("Default"))
        self.assertEqual(model.state, "wallet.address")
        self.assertEqual(labels(model), [self.policy])
        model.act(click("Settings"))
        self.assertEqual(model.state, "wallet.menu")
        self.assertFalse(any(self.policy in line for line in labels(model)))
        model.act(click("Show detailed information"))
        self.assertEqual(model.state, "wallet.info")
        self.assertEqual(labels(model), ["Policy: " + self.policy])

    def test_a_row_that_sets_the_policy_is_heard(self):
        model = SpecModel(self.spec, start="wallets.list", variables={"wallets": ["Default"]})
        model.vars["policy"] = "Legacy, 2 of 3 multisig"
        model.act(click("Default"))
        self.assertEqual(labels(model), ["Legacy, 2 of 3 multisig"])

    def test_no_other_screen_carries_a_line_of_the_policy(self):
        for state in self.spec["states"]:
            model = SpecModel(self.spec, start=state)
            if model.state not in ("wallet.address", "wallet.info", "wallet.confirm"):
                self.assertFalse(any(self.policy in line for line in labels(model)), state)


if __name__ == "__main__":
    unittest.main(verbosity=2)
