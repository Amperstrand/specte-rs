#!/usr/bin/env python3
"""Probe suites for the rows IMP-020 added beyond the six recorded paths.

Writes Robot suites into scratch with the generator's own renderer, so the
checkout's story files and generated suites are not touched. Every step carries
an expectation. run_probes_in_model.py replays the same step lists in the spec
model, so one table shows the firmware and the model side by side.

  python3 make_probes.py <output dir> <round>     (run from a checkout root)
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, "tools")
import gen_robot  # noqa: E402

STORAGE_MENU = ["Save key", "Load key", "Delete key", "\uf053 Back"]
SETTINGS_MENU = ["Flash & SD card storage", "Enter passphrase", "Show recovery phrase", "Device settings"]
MAIN_MENU = ["Wallets", "Master public keys", "Settings"]
BYTES_ERROR = {"screen": "alert", "title": "Application error",
               "message": "Only 16-64 bytes can be generated with BIP-85"}


def recorded(story_id: str, upto: int) -> list[dict]:
    """The first `upto` steps of a story of the new file, as the firmware recorded them."""
    stories = {s["id"]: s for s in json.loads(Path("spec/stories/divergences_v1.json").read_text())["stories"]}
    return [{k: v for k, v in st.items() if k in ("action", "label", "value", "expect")}
            for st in stories[story_id]["steps"][:upto]]


NEW_KEY = [  # boot, PIN twice, generate a key, land on the main menu
    {"action": "pin", "value": "1234", "expect": {"screen": "pin", "title": "Confirm your PIN code"}},
    {"action": "pin", "value": "1234", "expect": {"screen": "menu", "buttons": ["Generate new key"]}},
    {"action": "click", "label": "Generate new key", "expect": {"screen": "mnemonic_new"}},
    {"action": "click", "label": "\uf00c Done", "expect": {"screen": "menu", "buttons": MAIN_MENU}},
]
TO_SETTINGS = NEW_KEY + [
    {"action": "click", "label": "Settings", "expect": {"screen": "menu", "buttons": SETTINGS_MENU}},
]
TO_STORAGE = TO_SETTINGS + [
    {"action": "click", "label": "Flash & SD card storage", "expect": {"screen": "menu", "buttons": STORAGE_MENU}},
]
TO_BYTES = NEW_KEY + [
    {"action": "click", "label": "Deterministic derivation (BIP-85)", "expect": {"screen": "menu", "title": "What do you want to derive?"}},
    {"action": "click", "label": "Raw entropy (16-64 bytes)", "expect": {"screen": "numeric_input", "title": "Enter derivation index"}},
    {"action": "key", "value": "\uf00c", "expect": {"screen": "numeric_input", "title": "Number of bytes to generate"}},
]
SAVE_KEY = TO_STORAGE + [  # ends in the storage menu with one key saved on the internal flash as "probe"
    {"action": "click", "label": "Save key", "expect": {"screen": "menu", "title": "Where to save?"}},
    {"action": "click", "label": "Internal flash", "expect": {"screen": "input", "title": "Enter a name for this seed"}},
    {"action": "text", "value": "probe"},
    {"action": "click", "label": "\uf00c Done", "expect": {"screen": "alert", "title": "Success!"}},
    {"action": "click", "label": "OK", "expect": {"screen": "menu", "buttons": STORAGE_MENU}},
]
USB_ERROR = [
    {"action": "click", "label": "Device settings", "expect": {"screen": "menu"}},
    {"action": "click", "label": "Communication", "expect": {"screen": "menu"}},
    {"action": "click", "label": "USB communication", "expect": {"screen": "host_settings"}},
    {"action": "click", "label": "Confirm", "expect": {"screen": "alert", "title": "Error!"}},
]
TO_ADDRESS_1 = recorded("divergence.wallet_address_after_info", 11)  # ends at: next -> Receiving address #1


def typed(number: str, title: str) -> list[dict]:
    return [{"action": "digits", "value": number},
            {"action": "key", "value": "\uf00c", "expect": {"screen": "qr_with_sd", "title": title, "note": "index: 0"}}]


ROUNDS: dict[str, list[tuple[str, str, list[dict]]]] = {
    "final": [
        ("probe.bytes_empty", "an empty byte entry is 32 bytes", TO_BYTES + typed("", "Derived 32-byte entropy")[1:]),
        ("probe.bytes_64", "64 bytes is accepted", TO_BYTES + typed("64", "Derived 64-byte entropy")),
        ("probe.bytes_65", "65 bytes is refused with the alert", TO_BYTES + [
            {"action": "digits", "value": "65"}, {"action": "key", "value": "\uf00c", "expect": BYTES_ERROR}]),
        ("probe.bytes_15", "15 bytes is refused with the alert", TO_BYTES + [
            {"action": "digits", "value": "15"}, {"action": "key", "value": "\uf00c", "expect": BYTES_ERROR}]),
        ("probe.storage_load_cancel", "Load key, then Cancel: the settings menu", TO_STORAGE + [
            {"action": "click", "label": "Load key", "expect": {"screen": "menu", "title": "Select a file", "buttons": ["Cancel"]}},
            {"action": "click", "label": "Cancel", "expect": {"screen": "menu", "buttons": SETTINGS_MENU}}]),
        ("probe.storage_delete_choose", "Delete key, choose the saved file: alert, OK, storage menu, file gone", SAVE_KEY + [
            {"action": "click", "label": "Delete key", "expect": {"screen": "menu", "title": "Select a file", "buttons": ["probe"]}},
            {"action": "click", "label": "probe",
             "expect": {"screen": "alert", "title": "Success!", "message": "Your key is deleted."}},
            {"action": "click", "label": "OK", "expect": {"screen": "menu", "buttons": STORAGE_MENU}},
            {"action": "click", "label": "Delete key", "expect": {"screen": "menu", "title": "Select a file", "buttons_exact": ["Cancel"]}}]),
        ("probe.storage_load_choose", "Load key, choose the saved file: alert, OK, settings menu", SAVE_KEY + [
            {"action": "click", "label": "Load key", "expect": {"screen": "menu", "title": "Select a file", "buttons": ["probe"]}},
            {"action": "click", "label": "probe",
             "expect": {"screen": "alert", "title": "Success!", "message": "Your key is loaded."}},
            {"action": "click", "label": "OK", "expect": {"screen": "menu", "buttons": SETTINGS_MENU}}]),
        ("probe.usb_first_item", "USB error during the first settings item: OK goes to the main menu", TO_SETTINGS
            + USB_ERROR + [{"action": "click", "label": "OK", "expect": {"screen": "menu", "buttons": MAIN_MENU}}]),
        ("probe.usb_after_same_network", "USB error after re-selecting the same network: OK goes to the settings menu",
            TO_SETTINGS + [
                {"action": "click", "label": "Switch network (Regtest)", "expect": {"screen": "menu", "buttons": ["Regtest"]}},
                {"action": "click", "label": "Regtest", "expect": {"screen": "menu", "buttons": SETTINGS_MENU}}]
            + USB_ERROR + [{"action": "click", "label": "OK", "expect": {"screen": "menu", "buttons": SETTINGS_MENU}}]),
        ("probe.usb_after_storage_back", "USB error after a storage menu visit: OK goes to the settings menu", TO_STORAGE + [
            {"action": "click", "label": "\uf053 Back", "expect": {"screen": "menu", "buttons": SETTINGS_MENU}}]
            + USB_ERROR + [{"action": "click", "label": "OK", "expect": {"screen": "menu", "buttons": SETTINGS_MENU}}]),
        ("probe.wallet_menu_back", "the wallet menu's Back returns to address #0", TO_ADDRESS_1 + [
            {"action": "click", "label": "\uf013 Settings", "expect": {"screen": "menu", "title": "Default"}},
            {"action": "click", "label": "\uf053 Back", "expect": {"screen": "wallet_address", "note": "Receiving address #0"}}]),
        ("probe.wallet_export_back", "the export menu's Back returns to address #0", TO_ADDRESS_1 + [
            {"action": "click", "label": "\uf013 Settings", "expect": {"screen": "menu", "title": "Default"}},
            {"action": "click", "label": "Export wallet descriptor", "expect": {"screen": "menu"}},
            {"action": "click", "label": "\uf053 Back", "expect": {"screen": "wallet_address", "note": "Receiving address #0"}}]),
    ],
    "r5": [
        ("probe.storage_save_back", "save a key, then Back: the settings menu with one press", SAVE_KEY + [
            {"action": "click", "label": "\uf053 Back", "expect": {"screen": "menu", "buttons": SETTINGS_MENU}},
            {"action": "click", "label": "\uf053 Back", "expect": {"screen": "menu", "buttons": MAIN_MENU}}]),
        ("probe.storage_save_load_cancel", "save a key, Load key, Cancel: the settings menu with one press", SAVE_KEY + [
            {"action": "click", "label": "Load key", "expect": {"screen": "menu", "title": "Select a file", "buttons": ["probe"]}},
            {"action": "click", "label": "Cancel", "expect": {"screen": "menu", "buttons": SETTINGS_MENU}}]),
    ],
}


def main() -> int:
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    stories = [{"id": i, "title": t, "tags": ["probe"], "setup": {"state": "boot"}, "steps": s}
               for i, t, s in ROUNDS[sys.argv[2]]]
    (out / "zz_probe.robot").write_text(gen_robot.render_suite(Path("zz_probe.json"), stories, {}))
    print(f"wrote {out / 'zz_probe.robot'} ({len(stories)} probes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
