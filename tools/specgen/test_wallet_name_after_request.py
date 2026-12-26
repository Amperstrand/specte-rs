#!/usr/bin/env python3
"""Known-answer tests for the wallet screen shown again after a host request.

  .venv/bin/python tools/specgen/test_wallet_name_after_request.py

In the legacy firmware a host request opens its screen as a popup over the active screen
and loads that same background screen object again when the popup closes:
  - `Specter.process_host_request` (src/specter.py:679, :686-687) passes `show_screen(popup=True)`
    on to the app (:715)
  - `AsyncGUI.open_popup` / `close_popup` / `show_screen` (src/gui/async_gui.py:54-65, :67-83)
    keeps `self.background` and loads it again after `await scr.result()`
  - `WalletManager.process_host_command` (src/apps/wallets/manager.py:252-259) confirms and adds
    the new wallet without touching the `WalletScreen` held in `self.background`
  - `VERIFY_ADDRESS` (src/apps/wallets/manager.py:260-274, the popup `WalletScreen` at :273) and
    `DERIVE_ADDRESS` (:275-290, `showaddr` at :683-724, the popup at :719-722) open another
    `WalletScreen` over the background screen

The Rust model keeps the five variables of `WALLET_VARS` (`wallet.name`, `index`, `branch`,
`address`, `policy`; rust/model/src/lib.rs:807) under a popup of the host and puts them back
when the request is over (`keep_wallet_screen` at :2562-2564, `request_over` at :2521-2556,
the five put back at :2540-2553; called at rust/model/src/host.rs:278 for `wallet.confirm` and
:332 for `wallet.address`). These tests verify that `SpecModel` does the same on both the
one-phase and the two-phase host path, keeps the newly added wallet in `wallets`, and moves
no variable on a `$pop` that is not the end of a host request.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "python"))

from specter_harness.spec import SpecModel, load_spec

XPUB = (
    "tpubDC5FSnBiZDMmhiuCmWAYsLwgLYrrT9rAqvTySfuCCrgsWz8wxMXUS9Tb9iVMvcRbvFcAHGkMD5Kx8koh4GquNGNTfohfk7pgjhaPCdXpoba"
)
ADD_LEGACY = f"addwallet Legacy&wpkh([73c5da0a/44h/1h/0h]{XPUB}/0/*)"
ADD_FOREIGN = f"addwallet Foreign&wpkh([73c5da0a/84h/1h/0h]{XPUB}/0/*)"
TEST_MNEMONIC = (
    "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about"
)
SETTINGS = "\uf013 Settings"
NEXT_ADDR = "\uf054"
BACK = "\uf053 Back"
DONE = "\uf00c Done"
DEFAULT_TITLE = "    Default  #708092 \uf040"


def click(label: str, flags: dict | None = None) -> dict:
    """Build a click action dict."""
    action: dict = {"do": "click", "label": label}
    if flags:
        action["flags"] = flags
    return action


def open_default_wallet(spec: dict) -> SpecModel:
    """Return a SpecModel standing on `wallet.address` for the `Default` wallet.

    These are the steps of the generated story gen.010 before its request of the host
    (#321, class B): the PIN, the recovery phrase, Wallets, `Default`.
    """
    model = SpecModel(spec, start="boot", variables={"network": "regtest", "test_mnemonic": True})
    model.act_pin("1234")
    model.act_pin("1234")
    model.act(click("Enter recovery phrase"))
    model.act({"do": "mnemonic", "value": TEST_MNEMONIC})
    model.act(click(DONE))
    model.act(click("Wallets"))
    model.act(click("Default"))
    if model.state != "wallet.address":
        raise AssertionError(f"the story did not reach wallet.address: {model.state}")
    return model


class WalletScreenAfterAddWallet(unittest.TestCase):
    """Host `addwallet` over a wallet screen (src/gui/async_gui.py:62-65, :78-80;
    src/apps/wallets/manager.py:252-259)."""

    def setUp(self) -> None:
        self.spec = load_spec()

    def test_gen010_after_the_request_the_wallet_screens_show_default(self) -> None:
        """gen.010: one-phase `addwallet Legacy&...` confirmed over `Default`. The four screens
        the story walks after its request show `Default` again; `Legacy` is in `wallets`."""
        model = open_default_wallet(self.spec)
        popup = model.act({"do": "host", "request": ADD_LEGACY, "confirm": "Confirm"})
        self.assertEqual(popup["state"], "wallet.confirm")
        self.assertEqual(popup["title"], 'Add wallet "Legacy"?')
        self.assertTrue(popup["popup"])
        self.assertEqual(model.host_result, "success")

        self.assertEqual(model.state, "wallet.address")
        self.assertEqual(model.vars["wallet.name"], "Default")
        self.assertEqual(model.trace[-1]["title"], DEFAULT_TITLE)
        self.assertEqual(model.vars["wallets"], ["Default", "Legacy"])

        menu = model.act(click(SETTINGS))
        self.assertEqual(menu["state"], "wallet.menu")
        self.assertEqual(menu["title"], "Default")

        export = model.act(click("Export wallet descriptor"))
        self.assertEqual(export["state"], "wallet.export")
        self.assertEqual(export["title"], "Export wallet Default")

        qr = model.act(click("Show QR code"))
        self.assertEqual(qr["state"], "wallet.export.qr")
        self.assertEqual(qr["title"], "Export wallet Default")

        model.act(click("Close"))
        model.act(click(BACK))
        self.assertEqual(model.trace[-1]["title"], DEFAULT_TITLE)
        wallets_list = model.act(click("Close"))
        self.assertEqual(wallets_list["state"], "wallets.list")
        self.assertEqual(
            [b["text"] for b in wallets_list["buttons"]],
            ["Default", "Legacy", BACK],
        )

    def test_the_name_is_what_the_port_gives(self) -> None:
        """`Wallet.parse` of the device: the name stands before the last `&`, and `Untitled`
        without one (src/apps/wallets/wallet.py:298-306). The port trims the name and gives
        `Untitled` to an empty one, where the device keeps both (#470, #489): the spec model
        follows the port."""
        descriptor = f"wpkh([73c5da0a/44h/1h/0h]{XPUB}/0/*)"
        for payload, name in [
            (f"Tom & Jerry&{descriptor}", "Tom & Jerry"),
            (f"a&b&{descriptor}", "a&b"),
            (f"  spaced  &{descriptor}", "spaced"),
            (f"&{descriptor}", "Untitled"),
            (descriptor, "Untitled"),
        ]:
            request = f"addwallet {payload}"
            model = open_default_wallet(self.spec)
            popup = model.act({"do": "host", "request": request, "confirm": "Confirm"})
            self.assertEqual(popup["state"], "wallet.confirm", payload)
            self.assertEqual(popup["title"], f'Add wallet "{name}"?', payload)
            self.assertEqual(model.host_result, "success", payload)
            self.assertEqual(model.vars["wallets"], ["Default", name], payload)
            # the two-phase path names the wallet the same
            model = open_default_wallet(self.spec)
            popup = model.act({"do": "host", "request": request, "stop_at_prompt": True})
            self.assertEqual(popup["title"], f'Add wallet "{name}"?', payload)
            self.assertEqual(model.vars["wallet.name"], name, payload)

    def test_two_phase_confirm_restores_default_and_keeps_legacy(self) -> None:
        """Two-phase `addwallet` (`stop_at_prompt=True`) confirmed over `Default` shows
        `Legacy` during the confirmation and restores `Default` on `$pop`."""
        model = open_default_wallet(self.spec)
        popup = model.act({"do": "host", "request": ADD_LEGACY, "stop_at_prompt": True})
        self.assertEqual(popup["state"], "wallet.confirm")
        self.assertEqual(popup["title"], 'Add wallet "Legacy"?')
        self.assertEqual(model.vars["wallet.name"], "Legacy")

        back = model.act(click("Confirm"))
        self.assertEqual(model.host_result, "success")
        self.assertEqual(back["state"], "wallet.address")
        self.assertEqual(back["title"], DEFAULT_TITLE)
        self.assertEqual(model.vars["wallet.name"], "Default")
        self.assertEqual(model.vars["wallets"], ["Default", "Legacy"])

        menu = model.act(click(SETTINGS))
        self.assertEqual(menu["title"], "Default")

    def test_one_phase_cancel_restores_default_and_adds_nothing(self) -> None:
        """One-phase `addwallet` cancelled over `Default` restores `Default` and leaves
        `wallets` unchanged."""
        model = open_default_wallet(self.spec)
        popup = model.act({"do": "host", "request": ADD_LEGACY, "confirm": "Cancel"})
        self.assertEqual(popup["state"], "wallet.confirm")
        self.assertEqual(model.host_result, "error: User cancelled")

        self.assertEqual(model.state, "wallet.address")
        self.assertEqual(model.trace[-1]["title"], DEFAULT_TITLE)
        self.assertEqual(model.vars["wallet.name"], "Default")
        self.assertEqual(model.vars["wallets"], ["Default"])

    def test_two_phase_cancel_restores_default_and_adds_nothing(self) -> None:
        """Two-phase `addwallet` cancelled over `Default` restores `Default` and leaves
        `wallets` unchanged."""
        model = open_default_wallet(self.spec)
        popup = model.act({"do": "host", "request": ADD_LEGACY, "stop_at_prompt": True})
        self.assertEqual(popup["state"], "wallet.confirm")

        back = model.act(click("Cancel"))
        self.assertEqual(model.host_result, "error: User cancelled")
        self.assertEqual(back["state"], "wallet.address")
        self.assertEqual(back["title"], DEFAULT_TITLE)
        self.assertEqual(model.vars["wallet.name"], "Default")
        self.assertEqual(model.vars["wallets"], ["Default"])

    def test_two_phase_foreign_wallet_confirm_and_cancel_restore_default(self) -> None:
        """Two-phase foreign-key `addwallet` traverses `prompt.wallet_nokey` -> `wallet.confirm`
        before `$pop` (src/apps/wallets/manager.py:675-681) and still restores `Default`."""
        for decision, expected_wallets in (
            ("Confirm", ["Default", "Foreign"]),
            ("Cancel", ["Default"]),
        ):
            with self.subTest(decision):
                model = open_default_wallet(self.spec)
                warn = model.act({"do": "host", "request": ADD_FOREIGN, "stop_at_prompt": True})
                self.assertEqual(warn["state"], "prompt.wallet_nokey")
                confirm_scr = model.act(click("Confirm"))
                self.assertEqual(confirm_scr["state"], "wallet.confirm")
                self.assertEqual(confirm_scr["title"], 'Add wallet "Foreign"?')
                back = model.act(click(decision))
                self.assertEqual(back["state"], "wallet.address")
                self.assertEqual(back["title"], DEFAULT_TITLE)
                self.assertEqual(model.vars["wallet.name"], "Default")
                self.assertEqual(model.vars["wallets"], expected_wallets)

    def test_one_phase_foreign_wallet_cancelled_at_warning_restores_default(self) -> None:
        """One-phase foreign-key `addwallet` cancelled at `prompt.wallet_nokey` restores
        `Default` and adds nothing."""
        model = open_default_wallet(self.spec)
        warn = model.act({"do": "host", "request": ADD_FOREIGN, "confirm": "Cancel"})
        self.assertEqual(warn["state"], "prompt.wallet_nokey")
        self.assertEqual(model.host_result, "error: User cancelled")
        self.assertEqual(model.state, "wallet.address")
        self.assertEqual(model.trace[-1]["title"], DEFAULT_TITLE)
        self.assertEqual(model.vars["wallet.name"], "Default")
        self.assertEqual(model.vars["wallets"], ["Default"])

    def test_delete_prompt_after_the_request_names_the_open_wallet(self) -> None:
        """After the request the prompt of deletion names the wallet the user opened, and its
        Confirm deletes that one, not the wallet the host just added
        (`src/apps/wallets/manager.py:127-135`)."""
        model = open_default_wallet(self.spec)
        model.act({"do": "host", "request": ADD_LEGACY, "confirm": "Confirm"})
        menu = model.act(click(SETTINGS))
        delete = next(b["text"] for b in menu["buttons"] if b["text"].endswith("Delete wallet"))
        prompt = model.act(click(delete))
        self.assertEqual(prompt["state"], "prompt.wallet_delete")
        self.assertEqual(
            prompt["message"],
            'You are deleting wallet "Default".\nAre you sure you want to do it?',
        )
        self.assertEqual(model.vars["wallets"], ["Default", "Legacy"])

        back = model.act(click("Confirm"))
        self.assertEqual(back["state"], "wallets.list")
        self.assertEqual(model.vars["wallets"], ["Legacy"])
        self.assertEqual([b["text"] for b in back["buttons"]], ["Legacy", BACK])

    def test_all_five_wallet_vars_restored_including_absent_ones(self) -> None:
        """All five `WALLET_VARS` (`wallet.name`, `index`, `branch`, `address`, `policy`) are
        restored on `$pop`, and variables absent before the popup stay absent afterwards."""
        model = open_default_wallet(self.spec)
        model.act(click(NEXT_ADDR))
        model.act(click(NEXT_ADDR))
        model.vars["branch"] = "Change"
        model.vars["policy"] = "Single key, wpkh"
        self.assertNotIn("address", model.vars)

        model.act({"do": "host", "request": ADD_LEGACY, "stop_at_prompt": True})
        model.vars["index"] = 99
        model.vars["branch"] = "Receiving"
        model.vars["address"] = "bcrt1qtemporary"
        model.vars["policy"] = "Legacy, pkh"

        back = model.act(click("Confirm"))
        self.assertEqual(back["state"], "wallet.address")
        self.assertEqual(model.vars["wallet.name"], "Default")
        self.assertEqual(model.vars["index"], 2)
        self.assertEqual(model.vars["branch"], "Change")
        self.assertEqual(model.vars["policy"], "Single key, wpkh")
        self.assertNotIn("address", model.vars)
        self.assertEqual(back["note"], "Change address #2")
        self.assertEqual(back["labels"], ["Single key, wpkh"])


class NonHostPopAndOtherHostPaths(unittest.TestCase):
    """Non-host `$pop` transitions and other host request endings leave unrelated variables alone."""

    def setUp(self) -> None:
        self.spec = load_spec()

    def test_non_host_prompt_overwrite_sd_pop_moves_no_variable(self) -> None:
        """A `$pop` from `prompt.overwrite_sd` (src/apps/wallets/wallet.py:93-96) is not the
        end of a host request and moves no wallet variable."""
        model = open_default_wallet(self.spec)
        model.act(click(NEXT_ADDR))
        model.vars["policy"] = "Custom policy"
        model.vars["address"] = "bcrt1qkept"
        model.act(click(SETTINGS))
        model.act(click("Export wallet descriptor"))
        prompt = model.act(click("Save to SD card", flags={"file_exists": True}))
        self.assertEqual(prompt["state"], "prompt.overwrite_sd")

        keys = ("wallet.name", "index", "branch", "address", "policy")
        before = {key: model.vars[key] for key in keys}
        back = model.act(click("Cancel"))
        self.assertEqual(back["state"], "wallet.export")
        self.assertEqual(back["title"], "Export wallet Default")
        self.assertEqual({key: model.vars[key] for key in keys}, before)

    def test_wallet_rename_pop_keeps_new_name_after_prior_host_request(self) -> None:
        """After a host `addwallet` finishes, renaming a wallet (`wallet.rename` -> Done -> `$pop`,
        src/apps/wallets/manager.py:136-146) keeps the new name without restoring the old one."""
        model = open_default_wallet(self.spec)
        model.act({"do": "host", "request": ADD_LEGACY, "confirm": "Confirm"})
        self.assertEqual(model.vars["wallet.name"], "Default")

        model.act(click(SETTINGS))
        model.act(click("\uf040 Change the name"))
        model.act({"do": "text", "value": "Savings"})
        back = model.act(click(DONE))
        self.assertEqual(back["state"], "wallets.list")
        self.assertEqual(model.vars["wallet.name"], "Savings")
        self.assertEqual(model.vars["wallets"], ["Savings", "Legacy"])

    def test_two_phase_showaddr_popup_restores_index_on_close_not_inner_pop(self) -> None:
        """Two-phase `showaddr` (src/apps/wallets/manager.py:275-290, :719-722) restores the
        underlying wallet's `index` when `Close` ends the popup, not on an inner `$pop`."""
        model = open_default_wallet(self.spec)
        model.act(click(NEXT_ADDR))
        self.assertEqual(model.vars["index"], 1)

        popup = model.act(
            {"do": "host", "request": "showaddr wpkh m/84h/1h/0h/0/0", "stop_at_prompt": True}
        )
        self.assertEqual(popup["state"], "wallet.address")
        # the popup is the screen of the address asked for, at the index of its path
        # (`WalletScreen(w, network, idx, branch_idx)`, src/apps/wallets/manager.py:719-722;
        # measured on the oracle, 2026-12-26: "Receiving address #0"), over the screen that
        # stands at index 1; the Rust model puts the same on the screen from what its wallet
        # shows (`show_address`, rust/model/src/wallet_screens.rs:241-252) (#559)
        self.assertEqual(popup["note"], "Receiving address #0")
        model.act(click(NEXT_ADDR))
        model.act(click(NEXT_ADDR))
        self.assertEqual(model.vars["index"], 2)

        model.act(click(SETTINGS))
        model.act(click("Export wallet descriptor"))
        model.act(click("Save to SD card", flags={"file_exists": True}))
        inner_back = model.act(click("Cancel"))
        self.assertEqual(inner_back["state"], "wallet.export")
        model.act(click(BACK))
        self.assertEqual(model.state, "wallet.address")

        closed = model.act(click("Close"))
        self.assertEqual(closed["state"], "wallet.address")
        self.assertEqual(model.vars["index"], 1)
        self.assertEqual(closed["note"], "Receiving address #1")

    def test_mnemonic_import_confirm_and_cancel_leave_no_stale_wallet_state(self) -> None:
        """`mnemonic.imported` Confirm enters `menu.main` without `$pop` (spec/flows/core.json:657-669;
        src/specter.py:674-677) and Cancel pops (spec/flows/core.json:670-676); neither leaves a
        saved wallet screen for a later `$pop` to put back."""
        model = open_default_wallet(self.spec)
        cancelled = model.act({"do": "host", "request": TEST_MNEMONIC, "confirm": "Cancel"})
        self.assertEqual(cancelled["state"], "mnemonic.imported")
        self.assertEqual(model.state, "wallet.address")
        self.assertEqual(model.vars["wallet.name"], "Default")

        confirmed = model.act({"do": "host", "request": TEST_MNEMONIC, "confirm": "Confirm"})
        self.assertEqual(confirmed["state"], "mnemonic.imported")
        self.assertEqual(model.state, "menu.main")
        self.assertEqual(model.vars["wallets"], ["Default"])
        self.assertIsNone(model._wallet_under)

    def test_refused_host_request_leaves_wallet_vars_untouched(self) -> None:
        """A host request refused before opening any screen leaves wallet variables intact."""
        model = open_default_wallet(self.spec)
        model.act(click(NEXT_ADDR))
        out = model.act({"do": "host", "request": "not a valid request"})
        self.assertIsNone(out["screen"])
        self.assertEqual(model.state, "wallet.address")
        self.assertEqual(model.vars["wallet.name"], "Default")
        self.assertEqual(model.vars["index"], 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
