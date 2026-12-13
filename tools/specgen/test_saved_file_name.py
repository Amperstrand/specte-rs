#!/usr/bin/env python3
"""Known-answer tests for the file names shown on save alerts and overwrite prompts.

  .venv/bin/python tools/specgen/test_saved_file_name.py

Every row of spec/flows/*.json that saves a file to the SD card shows the name the
legacy firmware writes:
  - wallet descriptor: `<name or wallet>.json` (src/apps/wallets/wallet.py:88-99)
  - single key: `<fingerprint>-<derivation with - for />.txt`
    (src/apps/xpubs/xpubs.py:282, :300-309)
  - every key of one account: `<specter-diy|ckcc>-<fingerprint>-<account>-all.<txt|json>`
    (src/apps/xpubs/xpubs.py:101-110, :141-161, :390-404)
  - several accounts: Specter-DIY `specter-diy-<fingerprint>-<from>-<to>.txt`, Cold Card
    `ckcc-<fingerprint>-<account>-all.json` and Back `None-<fingerprint>-<account>-all.json`,
    with the smaller account first (src/apps/xpubs/xpubs.py:132-135, :163-206)
  - BIP-85 mnemonic: `bip85-<fingerprint>-mnemonic-<words>-<index>.txt`
    (src/apps/bip85.py:118-136)
  - BIP-85 WIF, xprv, entropy: `bip85-<fingerprint>-<wif|xprv|hex-<bytes>>-<index>.txt`
    (src/apps/bip85.py:143-187)
  - plaintext mnemonic: `<first word>.txt` (src/keystore/ram.py:397-409)
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "python"))

from specter_harness.spec import SpecModel, load_spec

OK_KEY = {"do": "key", "value": "\uf00c"}
SAVE_SINGLE = "\uf0c7 Save to SD"
BACK = "\uf053 Back"


def click(label: str, flags: dict | None = None) -> dict:
    """Build a click action dict."""
    action: dict = {"do": "click", "label": label}
    if flags:
        action["flags"] = flags
    return action


def digits(value: str) -> dict:
    """Build a digits action dict."""
    return {"do": "digits", "value": value}


def unlocked_device(spec: dict, network: str = "regtest") -> SpecModel:
    """Return a SpecModel at menu.main with the test mnemonic loaded."""
    model = SpecModel(spec, start="boot", variables={"network": network, "test_mnemonic": True})
    model.act_pin("1234")
    model.act_pin("1234")
    model.act(click("Generate new key"))
    model.act(click("\uf00c Done"))
    assert model.state == "menu.main", model.state
    return model


class SingleKeySaves(unittest.TestCase):
    """Single-key exports from xpub.show (src/apps/xpubs/xpubs.py:282, :300-309)."""

    def setUp(self) -> None:
        self.spec = load_spec()

    def test_single_key_default_regtest(self) -> None:
        model = unlocked_device(self.spec, network="regtest")
        model.act(click("Master public keys"))
        model.act(click("Single key"))
        snap = model.act(click(SAVE_SINGLE))
        self.assertEqual(snap["state"], "alert.xpub_saved_single")
        self.assertEqual(snap["title"], "Saved!")
        self.assertEqual(
            snap["message"],
            "Extended public key is saved to the file:\n\n73c5da0a-84h-1h-0h.txt",
        )

    def test_single_key_mainnet_and_custom_account(self) -> None:
        model = unlocked_device(self.spec, network="main")
        model.act(click("Master public keys"))
        model.act(click("Change account number"))
        model.act(digits("3"))
        model.act(OK_KEY)
        model.act(click("Multisig"))
        snap = model.act(click(SAVE_SINGLE))
        self.assertEqual(snap["state"], "alert.xpub_saved_single")
        self.assertEqual(
            snap["message"],
            "Extended public key is saved to the file:\n\n73c5da0a-48h-0h-3h-2h.txt",
        )

    def test_single_key_from_more_keys(self) -> None:
        cases = (
            ("Single Taproot\nm/86h/1h/0h", "73c5da0a-86h-1h-0h.txt"),
            ("Single Nested Segwit\nm/49h/1h/0h", "73c5da0a-49h-1h-0h.txt"),
            ("Multisig Nested Segwit\nm/48h/1h/0h/1h", "73c5da0a-48h-1h-0h-1h.txt"),
        )
        for label, expected in cases:
            with self.subTest(label):
                model = unlocked_device(self.spec, network="regtest")
                model.act(click("Master public keys"))
                model.act(click("Show more keys"))
                model.act(click(label))
                snap = model.act(click(SAVE_SINGLE))
                self.assertEqual(
                    snap["message"],
                    f"Extended public key is saved to the file:\n\n{expected}",
                )

    def test_single_key_custom_derivation_strips_trailing_slash(self) -> None:
        model = unlocked_device(self.spec, network="regtest")
        model.act(click("Master public keys"))
        model.act(click("Enter custom derivation"))
        model.act(digits("84h1h5h7h"))
        model.act(OK_KEY)
        snap = model.act(click(SAVE_SINGLE))
        self.assertEqual(snap["state"], "alert.xpub_saved_single")
        self.assertEqual(
            snap["message"],
            "Extended public key is saved to the file:\n\n73c5da0a-84h-1h-5h-7h.txt",
        )


class AccountAndRangeSaves(unittest.TestCase):
    """Account and multi-account exports from xpubs.save_format (src/apps/xpubs/xpubs.py:101-206)."""

    def setUp(self) -> None:
        self.spec = load_spec()

    def test_one_account_both_formats(self) -> None:
        cases = (
            ("Specter-DIY (plaintext)", "specter-diy-73c5da0a-2-all.txt"),
            ("Cold Card (json)", "ckcc-73c5da0a-2-all.json"),
        )
        for fmt_label, expected in cases:
            with self.subTest(fmt_label):
                model = unlocked_device(self.spec)
                model.act(click("Master public keys"))
                model.act(click("Change account number"))
                model.act(digits("2"))
                model.act(OK_KEY)
                model.act(click("Export all keys for this account"))
                snap = model.act(click(fmt_label))
                self.assertEqual(snap["state"], "alert.xpub_saved")
                self.assertEqual(
                    snap["message"],
                    f"Public keys are saved to the file:\n\n{expected}",
                )

    def test_one_account_overwrite_prompt_and_confirm(self) -> None:
        model = unlocked_device(self.spec)
        model.act(click("Master public keys"))
        model.act(click("Export all keys for this account"))
        prompt = model.act(click("Cold Card (json)", flags={"file_exists": True}))
        self.assertEqual(prompt["state"], "prompt.xpubs_overwrite_sd")
        self.assertEqual(
            prompt["message"],
            "File ckcc-73c5da0a-0-all.json already exists on the SD card. Overwrite?",
        )
        saved = model.act(click("Confirm"))
        self.assertEqual(saved["state"], "alert.xpub_saved")
        self.assertEqual(
            saved["message"],
            "Public keys are saved to the file:\n\nckcc-73c5da0a-0-all.json",
        )

    def test_range_specter_diy_normal_and_reversed(self) -> None:
        cases = (
            (1, 4, "specter-diy-73c5da0a-1-4.txt"),
            (5, 2, "specter-diy-73c5da0a-2-5.txt"),
        )
        for start_acct, end_acct, expected in cases:
            with self.subTest((start_acct, end_acct)):
                model = SpecModel(
                    self.spec,
                    start="xpubs.save_format",
                    variables={
                        "xpubs.export": "range",
                        "from_account": start_acct,
                        "to_account": end_acct,
                    },
                )
                snap = model.act(click("Specter-DIY (plaintext)"))
                self.assertEqual(snap["state"], "alert.xpubs_saved_all")
                self.assertEqual(
                    snap["message"],
                    f"File was successfully saved under:\n\n{expected}",
                )

    def test_range_specter_diy_via_numeric_screens(self) -> None:
        model = unlocked_device(self.spec)
        model.act(click("Master public keys"))
        model.act(click("Export multiple accounts"))
        model.act(OK_KEY)
        model.act(digits("3"))
        model.act(OK_KEY)
        snap = model.act(click("Specter-DIY (plaintext)"))
        self.assertEqual(snap["state"], "alert.xpubs_saved_all")
        self.assertEqual(
            snap["message"],
            "File was successfully saved under:\n\nspecter-diy-73c5da0a-0-3.txt",
        )

    def test_range_coldcard_and_back_overwrite_prompt(self) -> None:
        cases = (
            ("Cold Card (json)", "ckcc-73c5da0a-2-all.json"),
            (BACK, "None-73c5da0a-2-all.json"),
        )
        for label, expected in cases:
            with self.subTest(label):
                model = SpecModel(
                    self.spec,
                    start="xpubs.save_format",
                    variables={
                        "xpubs.export": "range",
                        "from_account": 5,
                        "to_account": 2,
                    },
                )
                prompt = model.act(click(label, flags={"file_exists": True}))
                self.assertEqual(prompt["state"], "prompt.xpubs_overwrite_sd")
                self.assertEqual(
                    prompt["message"],
                    f"File {expected} already exists on the SD card. Overwrite?",
                )
                saved = model.act(click("Confirm"))
                self.assertEqual(saved["state"], "alert.xpubs_saved_all_cc")
                self.assertEqual(
                    saved["message"],
                    "All accounts are saved to corresponding files.",
                )


class Bip85Saves(unittest.TestCase):
    """BIP-85 mnemonic, WIF, xprv and entropy exports (src/apps/bip85.py:118-187)."""

    def setUp(self) -> None:
        self.spec = load_spec()

    def test_bip85_mnemonics(self) -> None:
        cases = (
            ("12-word mnemonic", "", "bip85-73c5da0a-mnemonic-12-0.txt"),
            ("18-word mnemonic", "4", "bip85-73c5da0a-mnemonic-18-4.txt"),
            ("24-word mnemonic", "7", "bip85-73c5da0a-mnemonic-24-7.txt"),
        )
        for item_label, idx, expected in cases:
            with self.subTest((item_label, idx)):
                model = unlocked_device(self.spec)
                model.act(click("Deterministic derivation (BIP-85)"))
                model.act(click(item_label))
                if idx:
                    model.act(digits(idx))
                model.act(OK_KEY)
                snap = model.act(click("Save to SD card"))
                self.assertEqual(snap["state"], "alert.bip85_saved")
                self.assertEqual(snap["message"], f"Mnemonic is saved as\n\n{expected}")

    def test_bip85_mnemonic_overwrite_prompt(self) -> None:
        model = unlocked_device(self.spec)
        model.act(click("Deterministic derivation (BIP-85)"))
        model.act(click("12-word mnemonic"))
        model.act(OK_KEY)
        prompt = model.act(click("Save to SD card", flags={"file_exists": True}))
        self.assertEqual(prompt["state"], "prompt.bip85_overwrite_sd")
        self.assertEqual(
            prompt["message"],
            "File bip85-73c5da0a-mnemonic-12-0.txt already exists on the SD card. Overwrite?",
        )
        saved = model.act(click("Confirm"))
        self.assertEqual(saved["state"], "alert.bip85_saved")
        self.assertEqual(
            saved["message"],
            "Mnemonic is saved as\n\nbip85-73c5da0a-mnemonic-12-0.txt",
        )

    def test_bip85_wif_xprv_and_entropy(self) -> None:
        cases = (
            ("WIF key (single private key)", "0", None, "bip85-73c5da0a-wif-0.txt"),
            ("Master private key (xprv)", "9", None, "bip85-73c5da0a-xprv-9.txt"),
            ("Raw entropy (16-64 bytes)", "", "", "bip85-73c5da0a-hex-32-0.txt"),
            ("Raw entropy (16-64 bytes)", "2", "64", "bip85-73c5da0a-hex-64-2.txt"),
        )
        for item_label, idx, nbytes, expected in cases:
            with self.subTest((item_label, idx, nbytes)):
                model = unlocked_device(self.spec)
                model.act(click("Deterministic derivation (BIP-85)"))
                model.act(click(item_label))
                if idx:
                    model.act(digits(idx))
                model.act(OK_KEY)
                if nbytes is not None:
                    if nbytes:
                        model.act(digits(nbytes))
                    model.act(OK_KEY)
                snap = model.act(click("Save to SD card"))
                self.assertEqual(snap["state"], "alert.bip85_saved")
                self.assertEqual(snap["message"], f"Data is saved as\n\n{expected}")


class WalletAndPlaintextMnemonicSaves(unittest.TestCase):
    """Wallet descriptor (src/apps/wallets/wallet.py:88-99) and plaintext mnemonic (src/keystore/ram.py:397-409)."""

    def setUp(self) -> None:
        self.spec = load_spec()

    def test_wallet_export_and_overwrite_prompt(self) -> None:
        model = unlocked_device(self.spec)
        model.act(click("Wallets"))
        model.act(click("Default"))
        model.act(click("Settings"))
        model.act(click("Export wallet descriptor"))
        prompt = model.act(click("Save to SD card", flags={"file_exists": True}))
        self.assertEqual(prompt["state"], "prompt.overwrite_sd")
        self.assertEqual(
            prompt["message"],
            "File Default.json already exists on the SD card. Overwrite?",
        )
        saved = model.act(click("Confirm"))
        self.assertEqual(saved["state"], "alert.wallet_exported")
        self.assertEqual(saved["message"], "Wallet descriptor is written to\n\nDefault.json")

    def test_wallet_overwrite_prompt_falls_back_to_wallet_json_when_unnamed(self) -> None:
        model = SpecModel(self.spec, start="wallet.export", variables={"wallet.name": ""})
        prompt = model.act(click("Save to SD card", flags={"file_exists": True}))
        self.assertEqual(prompt["state"], "prompt.overwrite_sd")
        self.assertEqual(
            prompt["message"],
            "File wallet.json already exists on the SD card. Overwrite?",
        )

    def test_plaintext_mnemonic_alert_and_overwrite_prompt(self) -> None:
        model = SpecModel(self.spec, start="prompt.mnemonic_sd_warning")
        prompt = model.act(click("Confirm", flags={"file_exists": True}))
        self.assertEqual(prompt["state"], "prompt.mnemonic_overwrite_sd")
        self.assertEqual(
            prompt["message"],
            "File abandon.txt already exists on the SD card. Overwrite?",
        )
        saved = model.act(click("Confirm"))
        self.assertEqual(saved["state"], "alert.mnemonic_saved")
        self.assertEqual(
            saved["message"],
            "You mnemonic is saved in plaintext to\n\nabandon.txt\n\nPlease keep it safe.",
        )

    def test_plaintext_mnemonic_uses_loaded_mnemonic_first_word(self) -> None:
        model = SpecModel(
            self.spec,
            start="prompt.mnemonic_sd_warning",
            variables={"mnemonic": "zoo abandon about"},
        )
        saved = model.act(click("Confirm"))
        self.assertEqual(saved["state"], "alert.mnemonic_saved")
        self.assertEqual(
            saved["message"],
            "You mnemonic is saved in plaintext to\n\nzoo.txt\n\nPlease keep it safe.",
        )
        self.assertEqual(model.vars["file"], "zoo.txt")
        self.assertEqual(model.vars["first word"], "zoo")

    def test_plaintext_mnemonic_ignores_derived_placeholder(self) -> None:
        model = SpecModel(
            self.spec,
            start="prompt.mnemonic_sd_warning",
            variables={"mnemonic": "derived mnemonic"},
        )
        saved = model.act(click("Confirm"))
        self.assertEqual(
            saved["message"],
            "You mnemonic is saved in plaintext to\n\nabandon.txt\n\nPlease keep it safe.",
        )

    def test_plaintext_mnemonic_end_to_end_from_settings(self) -> None:
        model = unlocked_device(self.spec)
        model.act(click("Settings"))
        model.act(click("Show recovery phrase"))
        model.act(click("Confirm"))
        model.act_pin("1234")
        model.act(click("Save to SD card (plaintext)"))
        saved = model.act(click("Confirm"))
        self.assertEqual(saved["state"], "alert.mnemonic_saved")
        self.assertEqual(
            saved["message"],
            "You mnemonic is saved in plaintext to\n\nabandon.txt\n\nPlease keep it safe.",
        )

    def test_direct_prompt_confirm_fills_file_from_format(self) -> None:
        model = SpecModel(
            self.spec,
            start="prompt.xpubs_overwrite_sd",
            variables={"xpubs.export": "account", "format": "specter-diy", "account": 4},
        )
        saved = model.act(click("Confirm"))
        self.assertEqual(saved["state"], "alert.xpub_saved")
        self.assertEqual(
            saved["message"],
            "Public keys are saved to the file:\n\nspecter-diy-73c5da0a-4-all.txt",
        )

    def test_missing_fingerprint_and_phrase_stay_empty(self) -> None:
        spec = dict(self.spec)
        spec["story_meta"] = {}
        model = SpecModel(
            spec,
            start="xpub.show",
            variables={"derivation": "m/84h/1h/0h"},
        )
        saved = model.act(click(SAVE_SINGLE))
        self.assertEqual(
            saved["message"],
            "Extended public key is saved to the file:\n\n-84h-1h-0h.txt",
        )
        plain = SpecModel(
            spec,
            start="prompt.mnemonic_sd_warning",
            variables={"first word": ""},
        )
        saved_plain = plain.act(click("Confirm"))
        self.assertEqual(plain.vars["first word"], "")
        self.assertEqual(plain.vars["file"], "")
        self.assertEqual(
            saved_plain["message"],
            "You mnemonic is saved in plaintext to\n\n.txt\n\nPlease keep it safe.",
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
