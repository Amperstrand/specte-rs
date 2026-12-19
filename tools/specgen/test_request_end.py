#!/usr/bin/env python3
"""Known-answer tests for the end of a request of the host in the spec model (#321, class C).

  .venv/bin/python tools/specgen/test_request_end.py

A request of the host that opens a screen opens it as a popup. The question is what is left
once a row ends the request.

The legacy closes the popup when the screen is answered, whatever the answer:
  - `Specter.process_host_request` (src/specter.py:679-687) passes `show_screen(popup=True)` on
    to the app (:715)
  - `AsyncGUI.show_screen` (src/gui/async_gui.py:67-83) waits for the result of the screen and
    closes the popup then (`close_popup`, :62-65), which loads the screen that was under it
  - `USBHost.process_command` (src/hosts/usb.py:77-81) answers `error: User cancelled` to nothing
    or to `False`, `success` to `True`, and the result otherwise

The Rust model ends the request where the row that ends it goes to `$pop` or walks out of the
screens the command table names for it (`was_request` and the rule, rust/model/src/lib.rs:1848,
:2003-2030; `in_request_screens`, :2464-2466; `leave_request`, :2472-2480). The screen shown then
is a popup only where the spec says it is a modal one (`snapshot`, :1399). A row that ends the
request without an answer gets one: a popup that closed or a Cancel is a user who backed out
(`error: User cancelled`), a way that went through is a success (:2018-2029). The answer is held
until the next action (`act`, :1770).

The spec model had neither after an imported mnemonic: the Confirm of `mnemonic.imported` goes to
`menu.main` and not to `$pop` (spec/flows/core.json:657-669), so its popup flag stayed on for every
later screen, and the row carries no answer. These tests walk the steps of the generated story
gen.002 (the imported-mnemonic popup from the main menu) on both roads of the model.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "python"))

from specter_harness.spec import SpecModel, load_spec

MNEMONIC = (
    "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about"
)
XPUB = (
    "tpubDC5FSnBiZDMmhiuCmWAYsLwgLYrrT9rAqvTySfuCCrgsWz8wxMXUS9Tb9iVMvcRbvFcAHGkMD5Kx8koh4GquNGNTfohfk7pgjhaPCdXpoba"
)
ADD_OURS = f"addwallet Legacy&wpkh([73c5da0a/44h/1h/0h]{XPUB}/0/*)"
ADD_FOREIGN = f"addwallet Foreign&wpkh([73c5da0a/84h/1h/0h]{XPUB}/0/*)"
SIGNMESSAGE = "signmessage m/84h/1h/0h/0/0 ascii:hello specter"
DONE = "\uf00c Done"


def click(label: str) -> dict:
    """Build a click action dict."""
    return {"do": "click", "label": label}


def device_with_key(spec: dict) -> SpecModel:
    """Return a SpecModel on `menu.main`, a device with the test key and no wallet opened.

    These are the first five steps of the generated story gen.002: the PIN, twice, the recovery
    phrase, `<DONE>`. The request of the host is its sixth step.
    """
    model = SpecModel(spec, start="boot", variables={"network": "regtest", "test_mnemonic": True})
    model.act_pin("1234")
    model.act_pin("1234")
    model.act(click("Enter recovery phrase"))
    model.act({"do": "mnemonic", "value": MNEMONIC})
    model.act(click(DONE))
    if model.state != "menu.main":
        raise AssertionError(f"the story did not reach menu.main: {model.state}")
    return model


class TheImportedMnemonic(unittest.TestCase):
    """The request of gen.002: a mnemonic the host sends, answered on `mnemonic.imported`."""

    def setUp(self) -> None:
        self.spec = load_spec()

    def test_confirmed_import_ends_the_request_with_no_popup_and_success(self) -> None:
        """Confirm loads the key and goes to `menu.main` (spec/flows/core.json:657-669): the main
        menu is no popup, the answer is the one the command table names (spec/flows/host.json:224),
        and the wallets are what the row sets."""
        model = device_with_key(self.spec)
        frame = model.act({"do": "host", "request": MNEMONIC, "confirm": "Confirm"})
        self.assertEqual((frame["state"], frame["popup"]), ("mnemonic.imported", True))
        self.assertEqual(frame["title"], "Imported mnemonic:")

        self.assertEqual(model.state, "menu.main")
        self.assertIs(model.trace[-1]["popup"], False)
        self.assertFalse(model.in_host_request)
        self.assertEqual(model.host_result, "success")
        self.assertEqual(self.spec["commands"]["import_mnemonic"]["response"], "success")
        self.assertTrue(model.vars["mnemonic_loaded"])
        self.assertEqual(model.vars["wallets"], ["Default"])

    def test_cancelled_import_ends_the_request_backed_out(self) -> None:
        """Cancel pops (spec/flows/core.json:670-676): the screen under is no popup, the answer is
        the one the USB host of the legacy gives to nothing, and no variable moved."""
        model = device_with_key(self.spec)
        before = {key: model.vars.get(key) for key in ("mnemonic_loaded", "wallets", "wallet.name")}
        frame = model.act({"do": "host", "request": MNEMONIC, "confirm": "Cancel"})
        self.assertEqual((frame["state"], frame["popup"]), ("mnemonic.imported", True))

        self.assertEqual(model.state, "menu.main")
        self.assertIs(model.trace[-1]["popup"], False)
        self.assertEqual(model.host_result, "error: User cancelled")
        self.assertEqual({key: model.vars.get(key) for key in before}, before)

    def test_no_later_screen_of_the_story_is_a_popup(self) -> None:
        """The seventh step of gen.002, `Wallets`: with the request over the flag is off for the
        screens that follow, and the answer is held until the next action."""
        model = device_with_key(self.spec)
        model.act({"do": "host", "request": MNEMONIC, "confirm": "Confirm"})
        self.assertEqual(model.host_result, "success")

        later = model.act(click("Wallets"))
        self.assertEqual((later["state"], later["popup"]), ("wallets.list", False))
        self.assertIsNone(model.host_result)
        self.assertTrue(all(snap["popup"] is False for snap in model.trace[-2:]))

    def test_the_flag_is_on_while_the_request_is_open(self) -> None:
        """The road of the harness (`stop_at_prompt`): the popup is shown until the click, and the
        click that answers it ends the request the same way."""
        for label, answer in (("Confirm", "success"), ("Cancel", "error: User cancelled")):
            with self.subTest(label):
                model = device_with_key(self.spec)
                popup = model.act({"do": "host", "request": MNEMONIC, "stop_at_prompt": True})
                self.assertEqual((popup["state"], popup["popup"]), ("mnemonic.imported", True))
                self.assertTrue(model.in_host_request)
                self.assertIsNone(model.host_result)

                after = model.act(click(label))
                self.assertEqual((after["state"], after["popup"]), ("menu.main", False))
                self.assertFalse(model.in_host_request)
                self.assertEqual(model.host_result, answer)


class WhatDoesNotChange(unittest.TestCase):
    """The end of a request that was right before, and the popups that are not its own."""

    def setUp(self) -> None:
        self.spec = load_spec()

    def test_a_request_ended_by_pop_answers_what_its_row_says(self) -> None:
        """A prompt of the host answers the answer of its row, on both ways, and is no popup after."""
        answered = (
            ("bip39: " + MNEMONIC, "Confirm", "success"),
            ("bip39: " + MNEMONIC, "Cancel", "error: User cancelled"),
            ("setlabel Foo", "Confirm", "Foo"),
            ("setlabel Foo", "Cancel", "error: User cancelled"),
            (SIGNMESSAGE, "Confirm", "A" * 87 + "="),
            (SIGNMESSAGE, "Cancel", "error: User cancelled"),
            (ADD_OURS, "Confirm", "success"),
            (ADD_OURS, "Cancel", "error: User cancelled"),
            (ADD_FOREIGN, "Confirm", "success"),
            (ADD_FOREIGN, "Cancel", "error: User cancelled"),
        )
        for request, confirm, answer in answered:
            with self.subTest(request=request[:24], confirm=confirm):
                model = device_with_key(self.spec)
                frame = model.act({"do": "host", "request": request, "confirm": confirm})
                self.assertIs(frame["popup"], True)
                self.assertEqual(model.state, "menu.main")
                self.assertIs(model.trace[-1]["popup"], False)
                self.assertEqual(model.host_result, answer)

    def test_a_request_on_two_screens_is_a_popup_until_the_second_is_answered(self) -> None:
        """The warning of a foreign key and the confirmation that follows are popups of the
        request; the request ends on the second."""
        model = device_with_key(self.spec)
        warn = model.act({"do": "host", "request": ADD_FOREIGN, "confirm": "Confirm"})
        self.assertEqual((warn["state"], warn["popup"]), ("prompt.wallet_nokey", True))

        second, last = model.trace[-2:]
        self.assertEqual((second["state"], second["popup"]), ("wallet.confirm", True))
        self.assertEqual((last["state"], last["popup"]), ("menu.main", False))
        self.assertEqual(model.host_result, "success")
        self.assertEqual(model.vars["wallets"], ["Default", "Foreign"])

        model = device_with_key(self.spec)
        model.act({"do": "host", "request": ADD_FOREIGN, "stop_at_prompt": True})
        warned = model.act(click("Confirm"))
        self.assertEqual((warned["state"], warned["popup"]), ("wallet.confirm", True))
        self.assertIsNone(model.host_result)

    def test_a_screen_that_is_a_popup_for_its_own_reason_keeps_its_flag(self) -> None:
        """`qr.scan` is a modal screen of the spec (spec/flows/host.json:266-275): it is a popup
        after a request of the host as it is without one."""
        without = device_with_key(self.spec)
        scan = without.act(click("Scan QR code"))
        self.assertEqual((scan["state"], scan["popup"]), ("qr.scan", True))

        model = device_with_key(self.spec)
        model.act({"do": "host", "request": MNEMONIC, "confirm": "Confirm"})
        scan = model.act(click("Scan QR code"))
        self.assertEqual((scan["state"], scan["popup"]), ("qr.scan", True))

    def test_a_request_refused_before_its_screen_opens_no_popup(self) -> None:
        """A request no app knows answers its line without a screen; none is a popup after."""
        model = device_with_key(self.spec)
        depth = len(model.stack)
        out = model.act({"do": "host", "request": "not a valid request"})
        self.assertIsNone(out["screen"])
        self.assertNotIn("popup", out)
        # the line shows what is left of the request after its first 240 bytes: nothing (#176)
        self.assertEqual(
            model.host_result,
            "error: Can't find matching app for this request:\n\n b''",
        )
        self.assertEqual(model.state, "menu.main")
        self.assertEqual(len(model.stack), depth)
        self.assertFalse(model.as_popup)
        self.assertFalse(model.in_host_request)
        self.assertIs(model.act(click("Wallets"))["popup"], False)

    def test_a_request_without_a_screen_opens_no_popup(self) -> None:
        """A command the tables answer opens nothing, and leaves no request waiting."""
        model = device_with_key(self.spec)
        out = model.act({"do": "host", "request": "fingerprint"})
        self.assertIsNone(out["screen"])
        self.assertEqual(model.host_result, "73c5da0a")
        self.assertEqual(model.state, "menu.main")
        self.assertFalse(model.as_popup)
        self.assertFalse(model.in_host_request)
        self.assertIs(model.act(click("Wallets"))["popup"], False)


if __name__ == "__main__":
    unittest.main(verbosity=2)
