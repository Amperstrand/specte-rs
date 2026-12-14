"""The ways to the saves of the legacy, from the main menu of the device and back.

One function per save, for the tests of the card (`test_sdcard.py`) and its journey
(`journey.py`, "what the card holds"). Each takes two calls of the tool that drives the device:
`click(text)` taps the button of that text and says the screen that follows, and `command(line)`
sends a line of the console as it is. Each `to_` goes from the main menu to the click that
saves, and says the screen that follows it: the alert of the legacy, its prompt, or its error.
Each `back_` returns from that screen to the main menu.

The labels are those of the recorded stories, glyph included (`\uf00c Done`, `\uf013 Settings`).
"""

from __future__ import annotations

import json

PIN = "1234"
DONE = "\uf00c Done"
OK = "\uf00c"
BACK = "\uf053 Back"
SETTINGS = "\uf013 Settings"
SAVE_KEY = "\uf0c7 Save to SD"


def main_menu(screen: dict) -> bool:
    """Whether the screen is the main menu of a device with its key."""
    return screen.get("title") == "What do you want to do?" and "Lock device" in [
        button.get("text") for button in screen.get("buttons") or []
    ]


def enter_the_pin(command) -> int:
    """The PIN typed until the device is past its pad. Said: how many times it was typed. A
    device that keeps its PIN from one start to the next (the loopback with an image of the
    flash, `--flash`) asks for the one set before, and one entry opens it; a device that keeps
    nothing asks for a PIN to be chosen and confirmed, and the entry is typed twice (the pad
    asks again between the two). No screen is asked of the device on the way: some tests read
    the lines the tool sends. A start that warns of attempts spent is not opened from here (the
    tests spend none): its pad refuses the PIN, and the journey ends there."""
    for typed in (1, 2):
        if command(json.dumps({"cmd": "pin", "value": PIN})).get("template") != "pin":
            return typed
    return 2


def unlocked(click, command, words: str, screen) -> None:
    """A device up to its main menu, past its pad (`enter_the_pin`), with `words` for key (as
    `unlock_with` of the journeys)."""
    enter_the_pin(command)
    click("Enter recovery phrase")
    command(json.dumps({"cmd": "mnemonic", "value": words}))
    click(DONE)
    if not main_menu(screen()):
        raise AssertionError(f"the device is not at its main menu: {screen()}")


def to_wallet_save(click, command) -> dict:
    """The descriptor of the wallet `Default` (src/apps/wallets/wallet.py:88-99). Every way
    takes the same two calls, and this one asks `command` nothing."""
    click("Wallets")
    click("Default")
    click(SETTINGS)
    click("Export wallet descriptor")
    return click("Save to SD card")


def back_from_wallet(click, screen) -> None:
    click(BACK)
    click(BACK)
    click("Close")
    click(BACK)
    assert main_menu(screen()), screen()


def to_single_key_save(click, command) -> dict:
    click("Master public keys")
    click("Single key")
    return click(SAVE_KEY)


def back_from_single_key(click, screen) -> None:
    click("Close")
    click(BACK)
    assert main_menu(screen()), screen()


def to_account_save(click, command, choice: str = "Specter-DIY (plaintext)") -> dict:
    click("Master public keys")
    click("Export all keys for this account")
    return click(choice)


def back_from_account(click, screen) -> None:
    click("Close")
    assert main_menu(screen()), screen()


def to_range_save(click, command, first: str, last: str, choice: str = "Specter-DIY (plaintext)") -> dict:
    """The way of "Export multiple accounts": the first and the last account on two numeric
    screens, then the format (src/apps/xpubs/xpubs.py:111-135). The legacy takes the smaller
    first."""
    click("Master public keys")
    click("Export multiple accounts")
    _entry(click, command, first)
    _entry(click, command, last)
    return click(choice)


def back_from_range(click, screen) -> None:
    """The alert of a range has OK, and the app ends there (src/apps/xpubs/xpubs.py:139,
    `return False`)."""
    click("OK")
    assert main_menu(screen()), screen()


def to_bip85_save(click, command, item: str = "12-word mnemonic", index: str = "1") -> dict:
    """A mnemonic of BIP-85, or a WIF or an xprv: the index is asked, then the screen that saves."""
    click("Deterministic derivation (BIP-85)")
    click(item)
    _entry(click, command, index)
    return click("Save to SD card")


def back_from_bip85(click, screen) -> None:
    """The legacy shows the menu of the app once after the alert, and Back ends it
    (src/apps/bip85.py:142, `return True`). The port showed it twice until #190 took the
    second push out of the rows (#177)."""
    click("Close")
    click(BACK)
    assert main_menu(screen()), screen()


def to_mnemonic_plaintext(click, command) -> dict:
    """Up to the click that saves: without a card the keystore refuses here, before its prompt."""
    click("Settings")
    click("Show recovery phrase")
    click("Confirm")
    command(json.dumps({"cmd": "pin", "value": PIN}))
    return click("Save to SD card (plaintext)")


def to_mnemonic_save(click, command) -> dict:
    to_mnemonic_plaintext(click, command)
    return click("Confirm")


def back_from_mnemonic(click, screen) -> None:
    """The legacy shows the export screen again after the alert, and OK on it returns to the
    settings (src/keystore/ram.py:375-411). The port showed it twice until #190 took the
    second push out of the row (#177)."""
    click(BACK)
    click("OK")
    click(BACK)
    assert main_menu(screen()), screen()


def to_bip85_entropy_save(click, command, index: str = "1", bytes_count: str = "32") -> dict:
    """Raw entropy of BIP-85: the index is asked first, as for every item of the app, then the
    count of bytes (src/apps/bip85.py:92-100, then :152-163)."""
    click("Deterministic derivation (BIP-85)")
    click("Raw entropy (16-64 bytes)")
    _entry(click, command, index)
    _entry(click, command, bytes_count)
    return click("Save to SD card")


def _entry(click, command, entry: str) -> None:
    """What is typed on a numeric screen, then its OK."""
    for digit in entry:
        command(json.dumps({"cmd": "digits", "value": digit}))
    command(json.dumps({"cmd": "key", "value": OK}))


def every_save(click, command, screen, fingerprint: str, first_word: str) -> dict[str, dict]:
    """Every save of the way of the tests, each from the main menu and back: the descriptor of
    the wallet, one key, every key of an account in both formats, a mnemonic, a WIF, an xprv
    and entropy of BIP-85, and the mnemonic in plaintext. Said: the alert of each save, by
    the name of the file the legacy writes."""
    alerts = {}
    alerts["Default.json"] = to_wallet_save(click, command)
    back_from_wallet(click, screen)
    alerts[f"{fingerprint}-84h-1h-0h.txt"] = to_single_key_save(click, command)
    back_from_single_key(click, screen)
    alerts[f"specter-diy-{fingerprint}-0-all.txt"] = to_account_save(click, command)
    back_from_account(click, screen)
    alerts[f"ckcc-{fingerprint}-0-all.json"] = to_account_save(click, command, "Cold Card (json)")
    back_from_account(click, screen)
    alerts[f"bip85-{fingerprint}-mnemonic-12-1.txt"] = to_bip85_save(click, command)
    back_from_bip85(click, screen)
    alerts[f"bip85-{fingerprint}-wif-1.txt"] = to_bip85_save(click, command, "WIF key (single private key)")
    back_from_bip85(click, screen)
    alerts[f"bip85-{fingerprint}-xprv-1.txt"] = to_bip85_save(click, command, "Master private key (xprv)")
    back_from_bip85(click, screen)
    alerts[f"bip85-{fingerprint}-hex-32-1.txt"] = to_bip85_entropy_save(click, command)
    back_from_bip85(click, screen)
    alerts[f"{first_word}.txt"] = to_mnemonic_save(click, command)
    back_from_mnemonic(click, screen)
    return alerts


def expected_alerts(fingerprint: str, first_word: str) -> dict[str, tuple[str, str]]:
    return {
        "Default.json": ("Success!", "Wallet descriptor is written to\n\nDefault.json"),
        f"{fingerprint}-84h-1h-0h.txt": ("Saved!", f"Extended public key is saved to the file:\n\n{fingerprint}-84h-1h-0h.txt"),
        f"specter-diy-{fingerprint}-0-all.txt": ("Saved!", f"Public keys are saved to the file:\n\nspecter-diy-{fingerprint}-0-all.txt"),
        f"ckcc-{fingerprint}-0-all.json": ("Saved!", f"Public keys are saved to the file:\n\nckcc-{fingerprint}-0-all.json"),
        f"bip85-{fingerprint}-mnemonic-12-1.txt": ("Success", f"Mnemonic is saved as\n\nbip85-{fingerprint}-mnemonic-12-1.txt"),
        f"bip85-{fingerprint}-wif-1.txt": ("Success", f"Data is saved as\n\nbip85-{fingerprint}-wif-1.txt"),
        f"bip85-{fingerprint}-xprv-1.txt": ("Success", f"Data is saved as\n\nbip85-{fingerprint}-xprv-1.txt"),
        f"bip85-{fingerprint}-hex-32-1.txt": ("Success", f"Data is saved as\n\nbip85-{fingerprint}-hex-32-1.txt"),
        f"{first_word}.txt": ("Mnemonic is saved!", f"You mnemonic is saved in plaintext to\n\n{first_word}.txt\n\nPlease keep it safe."),
    }
