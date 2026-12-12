#!/usr/bin/env python3
"""Known-answer tests for the ways back that showed a screen twice (#177, #132, #188).

  .venv/bin/python tools/specgen/test_ways_back.py

Eight rows of the flows pushed a name that was on the stack already: the row that entered the
screen they start from had pushed it. The `$pop` of the way back took the second name and left
the first, so the screen under showed twice where the legacy shows it once (src/apps/bip85.py:118-142,
src/keystore/ram.py:401-411, src/apps/wallets/manager.py:112-146). Seven more rows did the same,
on the QR alert of BIP-85, on the storage on flash and on the creation of a wallet from the screen
of a master public key (src/apps/bip85.py:112-142, src/keystore/flash.py:275-362,
src/apps/xpubs/xpubs.py:349-379). The rows push nothing now and the way back takes the one entry.

What each test holds: the screen the way back lands on, the stack as it was before the detour,
and that the tap after it leaves. spec/stories/ways_back_v1.json walks the same ways on every
executor as the legacy simulator showed them. The way back after a delete on flash is walked by
the story storage.flash_key_deleted of spec/stories/legacy_v1.json since the models list the
saved key files (#224); the list itself is held here. One way is here only: the way by the
`title` row of the address screen, because the simulators have no button for it. The chain of
the master public keys is walked to its end here alone: the story xpubs.wallet_confirm
(spec/stories/legacy_v1.json) walks it to the confirmation, and no story goes on from there,
the wallet of the port making no wallet on the device yet (rust/crypto/README.md:178).
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "python"))

from specter_harness.spec import SpecError, SpecModel, load_spec  # noqa: E402

OK_KEY = {"do": "key", "value": "\uf00c"}


def click(label):
    return {"do": "click", "label": label}


def text(value):
    return {"do": "text", "value": value}


def digits(value):
    return {"do": "digits", "value": value}


# the rows that pushed a name already on the stack, and the name each pushed
ROWS = (
    ("bip85.mnemonic", "alert.bip85_saved", "bip85.menu"),
    ("bip85.wif", "alert.bip85_saved", "bip85.menu"),
    ("bip85.xprv", "alert.bip85_saved", "bip85.menu"),
    ("bip85.entropy", "alert.bip85_saved", "bip85.menu"),
    ("prompt.mnemonic_sd_warning", "alert.mnemonic_saved", "mnemonic.export"),
    ("wallet.address", "wallet.rename", "wallets.list"),
    ("wallet.menu", "wallet.rename", "wallets.list"),
    ("wallet.menu", "prompt.wallet_delete", "wallets.list"),
)

# the seven rows of the same shape that the reading of the tables found (#188)
MORE_ROWS = (
    ("bip85.mnemonic", "bip85.qr", "bip85.menu"),
    ("storage.name", "alert.key_stored", "storage.flash"),
    ("prompt.file_exists", "alert.key_stored", "storage.flash"),
    ("storage.select_file", "alert.key_deleted", "storage.flash"),
    ("xpub.show", "xpubs.create_wallet", "xpubs.menu"),
    ("xpubs.create_wallet", "wallet.name_input", "xpubs.menu"),
    ("wallet.name_input", "wallet.confirm", "xpubs.menu"),
)


def at_the_wallet():
    """A model on the address screen of the wallet Default; the list is the one entry under it."""
    model = SpecModel(load_spec(), start="wallets.list", variables={"wallets": ["Default"]})
    model.act(click("Default"))
    assert (model.state, model.stack) == ("wallet.address", ["wallets.list"]), (model.state, model.stack)
    return model


def device_with_a_key():
    """A model at the main menu of a device that holds the key the stories make."""
    model = SpecModel(load_spec(), start="boot", variables={"network": "regtest", "test_mnemonic": True})
    model.act_pin("1234")
    model.act_pin("1234")
    model.act(click("Generate new key"))
    model.act(click("\uf00c Done"))
    assert (model.state, model.stack) == ("menu.main", []), (model.state, model.stack)
    return model


def at_the_bip85_mnemonic():
    """A model on the screen of the mnemonic derived by BIP-85, the index left at its default."""
    model = device_with_a_key()
    model.act(click("Deterministic derivation (BIP-85)"))
    model.act(click("12-word mnemonic"))
    model.act(OK_KEY)
    assert (model.state, model.stack) == ("bip85.mnemonic", ["menu.main", "bip85.menu"]), (model.state, model.stack)
    return model


def at_the_storage_of_the_flash():
    """A model on the menu of the storage on flash, over the settings."""
    model = device_with_a_key()
    model.act(click("Settings"))
    model.act(click("Flash & SD card storage"))
    assert (model.state, model.stack) == ("storage.flash", ["menu.main", "settings"]), (model.state, model.stack)
    return model


def saved_to_the_flash(model):
    """Save the key under the name `My key` on the flash: the model is on the alert that says so."""
    model.act(click("Save key"))
    model.act(click("Internal flash"))
    model.act(text("My key"))
    model.act(click("\uf00c Done"))
    assert (model.state, model.stack) == ("alert.key_stored", ["menu.main", "settings", "storage.flash"]), (model.state, model.stack)
    return model


def leaves_the_storage(model):
    """OK on the alert of the storage, then Back twice: the storage menu once, the settings, the main menu."""
    model.act(click("OK"))
    assert (model.state, model.stack) == ("storage.flash", ["menu.main", "settings"]), "the storage menu is back, once"
    model.act(click("\uf053 Back"))
    assert (model.state, model.stack) == ("settings", ["menu.main"]), "one Back reaches the settings"
    model.act(click("\uf053 Back"))
    assert (model.state, model.stack) == ("menu.main", []), "one Back more reaches the main menu"


def at_the_xpub():
    """A model on the screen of the single master public key of the key the stories make."""
    model = device_with_a_key()
    model.act(click("Master public keys"))
    model.act(click("Single key"))
    assert (model.state, model.stack) == ("xpub.show", ["menu.main", "xpubs.menu"]), (model.state, model.stack)
    return model


def saved_as(model, name):
    """Save the key under `name` on the flash and leave the alert: the model is back on the storage menu."""
    model.act(click("Save key"))
    model.act(click("Internal flash"))
    model.act(text(name))
    model.act(click("\uf00c Done"))
    assert model.state == "alert.key_stored", model.state
    model.act(click("OK"))
    assert (model.state, model.stack) == ("storage.flash", ["menu.main", "settings"]), (model.state, model.stack)


def what_the_list_shows(model):
    """The screen of the file selection as the model holds it: its buttons, then the lines of its sections."""
    snap = model.snapshot()
    return [b["text"] for b in snap["buttons"]], snap["labels"]


def the_list(model):
    """Open the file selection with `Delete key` and read what it shows."""
    model.act(click("Delete key"))
    assert model.state == "storage.select_file", model.state
    return what_the_list_shows(model)


class TheWayBackFromTheNameScreenOfAWallet(unittest.TestCase):
    def leaves_the_wallet(self, model, how, way_back):
        """Take the detour by `how` and come back by `way_back`: the list is back with the wallet's
        entry gone, and one Back leaves it."""
        model.act(click("\uf013 Settings"))
        model.act(how)
        self.assertEqual(model.stack, ["wallets.list"], "the detour put no entry of its own on the stack")
        model.act(way_back)
        self.assertEqual((model.state, model.stack), ("wallets.list", []), "the list is back, as it was before the wallet was opened")
        model.act(click("\uf053 Back"))
        self.assertEqual((model.state, model.stack), ("menu.main", []), "one Back leaves the list")

    def test_by_the_button_of_the_menu(self):
        self.leaves_the_wallet(at_the_wallet(), click("\uf040 Change the name"), click("\uf053 Back"))

    def test_by_the_name_of_the_wallet_on_its_address_screen(self):
        # the row whose argument is `title`: this model takes it, the Rust one does not
        model = at_the_wallet()
        model.act(click("title"))
        self.assertEqual((model.state, model.stack), ("wallet.rename", ["wallets.list"]))
        model.act(click("\uf053 Back"))
        self.assertEqual((model.state, model.stack), ("wallets.list", []))
        model.act(click("\uf053 Back"))
        self.assertEqual((model.state, model.stack), ("menu.main", []))

    def test_by_the_prompt_of_the_delete(self):
        self.leaves_the_wallet(at_the_wallet(), click("\uf014 Delete wallet"), click("Cancel"))

    def test_done_with_another_name(self):
        model = at_the_wallet()
        model.act(click("\uf013 Settings"))
        model.act(click("\uf040 Change the name"))
        model.act(text("Renamed"))
        model.act(click("\uf00c Done"))
        self.assertEqual((model.state, model.vars["wallets"]), ("wallets.list", ["Renamed"]))
        self.assertEqual(model.stack, [])
        model.act(click("\uf053 Back"))
        self.assertEqual(model.state, "menu.main")

    def test_done_with_nothing_typed(self):
        model = at_the_wallet()
        model.act(click("\uf013 Settings"))
        model.act(click("\uf040 Change the name"))
        model.act(click("\uf00c Done"))
        self.assertEqual((model.state, model.vars["wallet.name"]), ("wallets.list", "Default"))
        self.assertEqual(model.stack, [])
        model.act(click("\uf053 Back"))
        self.assertEqual(model.state, "menu.main")

    def test_confirm_on_the_prompt_of_the_delete(self):
        model = at_the_wallet()
        model.act(click("\uf013 Settings"))
        model.act(click("\uf014 Delete wallet"))
        model.act(click("Confirm"))
        self.assertEqual((model.state, model.vars["wallets"]), ("wallets.list", []))
        self.assertEqual(model.stack, [])
        model.act(click("\uf053 Back"))
        self.assertEqual(model.state, "menu.main")

    def test_twice_in_a_row(self):
        # the second visit finds the list as the first one did
        model = at_the_wallet()
        for _ in range(2):
            model.act(click("\uf013 Settings"))
            model.act(click("\uf040 Change the name"))
            model.act(click("\uf053 Back"))
            self.assertEqual((model.state, model.stack), ("wallets.list", []))
            model.act(click("Default"))
            self.assertEqual((model.state, model.stack), ("wallet.address", ["wallets.list"]))
        model.act(click("Close"))
        self.assertEqual((model.state, model.stack), ("wallets.list", []))
        model.act(click("\uf053 Back"))
        self.assertEqual(model.state, "menu.main")


class TheWayBackFromAnAlertOfASave(unittest.TestCase):
    def saved_to_the_card(self, item):
        """A model on the alert that says the file is saved, from the item of the BIP-85 menu."""
        model = device_with_a_key()
        model.act(click("Deterministic derivation (BIP-85)"))
        self.assertEqual((model.state, model.stack), ("bip85.menu", ["menu.main"]))
        model.act(click(item))
        self.assertEqual((model.state, model.stack), ("numeric.bip85_index", ["menu.main", "bip85.menu"]))
        model.act(OK_KEY)
        if item == "Raw entropy (16-64 bytes)":
            # the index is left at its default: this model keeps the digits of the index on the
            # screen of the number of bytes
            model.act(digits("32"))
            model.act(OK_KEY)
        self.assertEqual(model.state, {"12-word mnemonic": "bip85.mnemonic", "WIF key (single private key)": "bip85.wif",
                                       "Master private key (xprv)": "bip85.xprv", "Raw entropy (16-64 bytes)": "bip85.entropy"}[item])
        self.assertEqual(model.stack, ["menu.main", "bip85.menu"])
        model.act(click("Save to SD card"))
        self.assertEqual((model.state, model.stack), ("alert.bip85_saved", ["menu.main", "bip85.menu"]),
                         "the alert put no entry of its own on the stack")
        return model

    def closes_to_the_menu_once(self, item):
        model = self.saved_to_the_card(item)
        model.act(click("Close"))
        self.assertEqual((model.state, model.stack), ("bip85.menu", ["menu.main"]), "the menu of derivation is back, once")
        model.act(click("\uf053 Back"))
        self.assertEqual((model.state, model.stack), ("menu.main", []), "one Back reaches the main menu")

    def test_the_mnemonic(self):
        self.closes_to_the_menu_once("12-word mnemonic")

    def test_the_wif_key(self):
        self.closes_to_the_menu_once("WIF key (single private key)")

    def test_the_master_private_key(self):
        self.closes_to_the_menu_once("Master private key (xprv)")

    def test_the_raw_entropy(self):
        self.closes_to_the_menu_once("Raw entropy (16-64 bytes)")

    def test_the_recovery_phrase_in_plaintext(self):
        model = device_with_a_key()
        model.act(click("Settings"))
        model.act(click("Show recovery phrase"))
        model.act(click("Confirm"))
        model.act_pin("1234")
        self.assertEqual((model.state, model.stack), ("mnemonic.export", ["menu.main", "settings"]))
        model.act(click("Save to SD card (plaintext)"))
        self.assertEqual((model.state, model.stack), ("prompt.mnemonic_sd_warning", ["menu.main", "settings", "mnemonic.export"]))
        model.act(click("Confirm"))
        self.assertEqual((model.state, model.stack), ("alert.mnemonic_saved", ["menu.main", "settings", "mnemonic.export"]),
                         "the alert put no entry of its own on the stack")
        model.act(click("\uf053 Back"))
        self.assertEqual((model.state, model.stack), ("mnemonic.export", ["menu.main", "settings"]),
                         "the recovery phrase is back, once")
        model.act(click("OK"))
        self.assertEqual((model.state, model.stack), ("settings", ["menu.main"]), "one OK reaches the settings")
        model.act(click("\uf053 Back"))
        self.assertEqual(model.state, "menu.main")

    def test_cancel_on_the_warning_of_the_plaintext_save(self):
        # the prompt of the warning pushes the export screen: its Cancel is a `$pop` that takes it
        model = device_with_a_key()
        model.act(click("Settings"))
        model.act(click("Show recovery phrase"))
        model.act(click("Confirm"))
        model.act_pin("1234")
        model.act(click("Save to SD card (plaintext)"))
        model.act(click("Cancel"))
        self.assertEqual((model.state, model.stack), ("mnemonic.export", ["menu.main", "settings"]))
        model.act(click("OK"))
        self.assertEqual(model.state, "settings")


class TheWayBackFromTheQrAlertOfBip85(unittest.TestCase):
    def test_close_shows_the_menu_of_derivation_once(self):
        model = at_the_bip85_mnemonic()
        model.act(click("Show QR code"))
        self.assertEqual((model.state, model.stack), ("bip85.qr", ["menu.main", "bip85.menu"]),
                         "the QR alert put no entry of its own on the stack")
        model.act(click("Close"))
        self.assertEqual((model.state, model.stack), ("bip85.menu", ["menu.main"]), "the menu of derivation is back, once")
        model.act(click("\uf053 Back"))
        self.assertEqual((model.state, model.stack), ("menu.main", []), "one Back reaches the main menu")

    def test_twice_in_a_row(self):
        # the second visit finds the menu of derivation as the first one did
        model = device_with_a_key()
        model.act(click("Deterministic derivation (BIP-85)"))
        for _ in range(2):
            model.act(click("12-word mnemonic"))
            model.act(OK_KEY)
            model.act(click("Show QR code"))
            model.act(click("Close"))
            self.assertEqual((model.state, model.stack), ("bip85.menu", ["menu.main"]))
        model.act(click("\uf053 Back"))
        self.assertEqual((model.state, model.stack), ("menu.main", []))


class TheWayBackFromAnAlertOfTheStorage(unittest.TestCase):
    def test_ok_on_the_alert_of_the_save_shows_the_storage_menu_once(self):
        leaves_the_storage(saved_to_the_flash(at_the_storage_of_the_flash()))

    def test_ok_on_the_alert_of_the_save_over_the_prompt_of_the_existing_file(self):
        model = at_the_storage_of_the_flash()
        model.act(click("Save key"))
        model.act(click("Internal flash"))
        model.vars["file_exists"] = True
        model.act(text("My key"))
        model.act(click("\uf00c Done"))
        self.assertEqual((model.state, model.stack), ("prompt.file_exists", ["menu.main", "settings", "storage.flash"]))
        model.act(click("Confirm"))
        self.assertEqual((model.state, model.stack), ("alert.key_stored", ["menu.main", "settings", "storage.flash"]),
                         "the alert put no entry of its own on the stack")
        leaves_the_storage(model)

    def test_ok_on_the_alert_of_the_delete_shows_the_storage_menu_once(self):
        # the way of the story storage.flash_key_deleted: the file saved before is the one on the list
        model = saved_to_the_flash(at_the_storage_of_the_flash())
        model.act(click("OK"))
        self.assertEqual(the_list(model), (["My key", "Cancel"], ["INTERNAL STORAGE"]))
        model.act(click("My key"))
        self.assertEqual((model.state, model.stack), ("alert.key_deleted", ["menu.main", "settings", "storage.flash"]),
                         "the alert put no entry of its own on the stack")
        leaves_the_storage(model)

    def test_twice_in_a_row(self):
        # the second save finds the storage menu as the first one did
        model = at_the_storage_of_the_flash()
        for _ in range(2):
            saved_to_the_flash(model)
            model.act(click("OK"))
            self.assertEqual((model.state, model.stack), ("storage.flash", ["menu.main", "settings"]), "the storage menu is back, once")
            model.act(click("\uf053 Back"))
            self.assertEqual((model.state, model.stack), ("settings", ["menu.main"]))
            model.act(click("Flash & SD card storage"))
            self.assertEqual((model.state, model.stack), ("storage.flash", ["menu.main", "settings"]))
        model.act(click("\uf053 Back"))
        self.assertEqual((model.state, model.stack), ("settings", ["menu.main"]))
        model.act(click("\uf053 Back"))
        self.assertEqual((model.state, model.stack), ("menu.main", []))


class TheListOfTheSavedKeyFiles(unittest.TestCase):
    """What `Delete key` shows, as the legacy shows it (`select_file` and `load_files`,
    src/keystore/flash.py:270-292): the files the keystore saved on the flash, by name, or the
    line that says there is none. The models listed the wallets there (#224)."""

    def test_no_file_saved(self):
        self.assertEqual(the_list(at_the_storage_of_the_flash()), (["Cancel"], ["INTERNAL STORAGE", "NO FILES FOUND"]))

    def test_the_file_saved_is_on_the_list_under_its_name(self):
        model = at_the_storage_of_the_flash()
        saved_as(model, "My key")
        self.assertEqual(the_list(model), (["My key", "Cancel"], ["INTERNAL STORAGE"]))
        self.assertEqual([b["value"] for b in model.snapshot()["buttons"]], ["file:reckless.My key", None],
                         "the value of the entry is the file of the keystore")

    def test_the_files_are_in_the_order_of_the_legacy(self):
        model = at_the_storage_of_the_flash()
        saved_as(model, "Zed")
        saved_as(model, "Ali")
        self.assertEqual(the_list(model)[0], ["Ali", "Zed", "Cancel"], "`files.sort()` of the legacy")

    def test_the_same_name_again_is_one_file(self):
        model = at_the_storage_of_the_flash()
        saved_as(model, "My key")
        saved_as(model, "My key")
        self.assertEqual(the_list(model)[0], ["My key", "Cancel"], "the file is overwritten, as the legacy overwrites it")

    def test_done_with_nothing_typed_saves_no_file(self):
        # the input of the legacy takes no empty entry (`min_length=1`, src/keystore/flash.py:315);
        # the alert of the save is the model's own here, it has no rule for the length of an entry
        model = at_the_storage_of_the_flash()
        model.act(click("Save key"))
        model.act(click("Internal flash"))
        model.act(click("\uf00c Done"))
        model.act(click("OK"))
        self.assertEqual(the_list(model)[0], ["Cancel"])

    def test_the_delete_removes_the_file_chosen(self):
        model = at_the_storage_of_the_flash()
        saved_as(model, "My key")
        saved_as(model, "Second")
        self.assertEqual(the_list(model)[0], ["My key", "Second", "Cancel"])
        model.act(click("Second"))
        model.act(click("OK"))
        self.assertEqual(the_list(model)[0], ["My key", "Cancel"], "the file chosen is gone, the other stays")

    def test_a_click_that_names_no_file_takes_no_row(self):
        model = at_the_storage_of_the_flash()
        saved_as(model, "My key")
        the_list(model)
        with self.assertRaises(SpecError):
            model.act(click("No such file"))

    def test_a_wipe_takes_the_files_with_it(self):
        # `wipe` deletes everything under /flash (src/platform.py:360-371)
        model = at_the_storage_of_the_flash()
        saved_as(model, "My key")
        model.act(click("\uf053 Back"))
        model.act(click("Device settings"))
        model.act(click("Wipe the device"))
        model.act(click("Confirm"))
        model.act_pin("1234")
        model.act_pin("1234")
        self.assertEqual((model.state, model.stack), ("menu.init", []), (model.state, model.stack))
        model.act(click("Load key"))
        self.assertEqual((model.state, model.stack), ("storage.select_file", ["menu.init"]), (model.state, model.stack))
        self.assertEqual(what_the_list_shows(model), (["Cancel"], ["INTERNAL STORAGE", "NO FILES FOUND"]))


class TheWayBackFromTheCreationOfAWalletFromAKey(unittest.TestCase):
    def test_back_on_the_menu_of_the_types_shows_the_menu_of_the_keys_once(self):
        model = at_the_xpub()
        model.act(click("\uf067 Create wallet"))
        self.assertEqual((model.state, model.stack), ("xpubs.create_wallet", ["menu.main", "xpubs.menu"]),
                         "the menu of the types put no entry of its own on the stack")
        model.act(click("\uf053 Back"))
        self.assertEqual((model.state, model.stack), ("xpubs.menu", ["menu.main"]),
                         "the menu of the keys is back, once, without the screen of the key")
        model.act(click("\uf053 Back"))
        self.assertEqual((model.state, model.stack), ("menu.main", []), "one Back reaches the main menu")

    def test_back_on_the_name_screen_shows_the_menu_of_the_keys_once(self):
        model = at_the_xpub()
        model.act(click("\uf067 Create wallet"))
        model.act(click("Legacy"))
        self.assertEqual((model.state, model.stack), ("wallet.name_input", ["menu.main", "xpubs.menu"]),
                         "the name screen put no entry of its own on the stack")
        model.act(click("\uf053 Back"))
        self.assertEqual((model.state, model.stack), ("xpubs.menu", ["menu.main"]),
                         "the menu of the keys is back, once, without the screen of the key and the menu of the types")
        model.act(click("\uf053 Back"))
        self.assertEqual((model.state, model.stack), ("menu.main", []), "one Back reaches the main menu")

    def test_twice_in_a_row(self):
        # the second visit finds the menu of the keys as the first one did
        model = at_the_xpub()
        for _ in range(2):
            model.act(click("\uf067 Create wallet"))
            model.act(click("Legacy"))
            model.act(click("\uf053 Back"))
            self.assertEqual((model.state, model.stack), ("xpubs.menu", ["menu.main"]))
            model.act(click("Single key"))
            self.assertEqual((model.state, model.stack), ("xpub.show", ["menu.main", "xpubs.menu"]))
        model.act(click("Close"))
        self.assertEqual((model.state, model.stack), ("xpubs.menu", ["menu.main"]))
        model.act(click("\uf053 Back"))
        self.assertEqual((model.state, model.stack), ("menu.main", []))

    def test_done_with_a_name_and_confirm_show_the_menu_of_the_keys_once(self):
        # the chain walked to its end, as the legacy simulator recorded it (the way
        # xpubs_wallet_created): Done is taken once a name is typed, and the confirmation puts no
        # entry of its own on the stack, so Confirm is back on the menu of the keys once, the wallet
        # made. The story xpubs.wallet_confirm stops on the confirmation: the wallet of the port
        # makes no wallet on the device yet. Until #124 the guard of the row named the variable of
        # the name with its spaces, and no model read it
        model = at_the_xpub()
        wallets_before = list(model.vars["wallets"])
        model.act(click("\uf067 Create wallet"))
        model.act(click("Legacy"))
        with self.assertRaises(SpecError):
            model.act(click("\uf00c Done"))
        self.assertEqual((model.state, model.stack), ("wallet.name_input", ["menu.main", "xpubs.menu"]), "nothing typed: Done is refused")
        model.act(text("My wallet"))
        self.assertEqual(model.act(click("\uf00c Done"))["title"], 'Add wallet "My wallet"?')
        self.assertEqual((model.state, model.stack), ("wallet.confirm", ["menu.main", "xpubs.menu"]),
                         "the confirmation put no entry of its own on the stack")
        model.act(click("Confirm"))
        self.assertEqual(model.vars["wallets"], wallets_before + ["My wallet"], "the wallet is made")
        self.assertEqual((model.state, model.stack), ("xpubs.menu", ["menu.main"]),
                         "the menu of the keys is back, once, without the screen of the key and the menu of the types")
        model.act(click("\uf053 Back"))
        self.assertEqual((model.state, model.stack), ("menu.main", []), "one Back reaches the main menu")


class TheRowsOfTheFlowTables(unittest.TestCase):
    """The rule, read from the flow tables: a row added later is judged with the others."""

    def test_the_fifteen_rows_push_nothing(self):
        spec = load_spec()
        self.assertEqual(len(ROWS + MORE_ROWS), 15)
        for start, target, pushed in ROWS + MORE_ROWS:
            rows = [t for t in spec["transitions"] if t["from"] == start and t.get("to") == target]
            self.assertEqual(len(rows), 1, (start, target))
            with self.subTest(row=[start, target]):
                self.assertFalse(rows[0].get("push"), f"the row pushes {pushed} again")


if __name__ == "__main__":
    unittest.main(verbosity=2)
