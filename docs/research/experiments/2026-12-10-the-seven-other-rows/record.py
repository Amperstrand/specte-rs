#!/usr/bin/env python3
"""Record the ways back of #177 and #132 on the legacy simulator, and write each as a story.

  tools/netns-exec .venv/bin/python /tmp/opencode/specte-triage/stale-push/record.py <out dir> [path names]

Every expectation is what the simulator sent after the step (`expect_from` of tools/crawl_legacy.py,
the crawler's own rule), so a story here is the legacy's own output.
"""
import json
import sys
from pathlib import Path

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT / "python"))
sys.path.insert(0, str(ROOT / "tools"))

import crawl_legacy as C  # noqa: E402
from specter_harness.device import DeviceSession, key_name  # noqa: E402
from specter_harness.spec import alias, normalize_label  # noqa: E402

out = Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)
wanted = sys.argv[2:]

OK = {"do": "key", "value": "<OK>"}


def click(label):
    return {"do": "click", "label": label}


def digits(value):
    return {"do": "digits", "value": value}


def text(value):
    return {"do": "text", "value": value}


NEW_KEY = [click("Generate new key"), click("<DONE>")]
TO_WALLET = [click("Wallets"), click("Default"), click("<SETTINGS>")]
BIP85 = [click("Deterministic derivation (BIP-85)")]

PATHS = {
    # the wallets list after the rename of a wallet (#132)
    "rename_back": NEW_KEY + TO_WALLET + [click("<EDIT>"), click("<BACK>"), click("<BACK>")],
    "rename_done": NEW_KEY + TO_WALLET + [click("<EDIT>"), text("Renamed"), click("<DONE>"), click("<BACK>")],
    "delete_cancel": NEW_KEY + TO_WALLET + [click("<TRASH>"), click("Cancel"), click("<BACK>")],
    "delete_confirm": NEW_KEY + TO_WALLET + [click("<TRASH>"), click("Confirm"), click("<BACK>")],
    # the menu of BIP-85 after an alert of a save (#177)
    "bip85_mnemonic_saved": NEW_KEY + BIP85 + [click("12-word mnemonic"), digits("1"), OK,
                                                click("Save to SD card"), click("Close"), click("<BACK>")],
    "bip85_wif_saved": NEW_KEY + BIP85 + [click("WIF key (single private key)"), digits("1"), OK,
                                          click("Save to SD card"), click("Close"), click("<BACK>")],
    "bip85_xprv_saved": NEW_KEY + BIP85 + [click("Master private key (xprv)"), digits("1"), OK,
                                           click("Save to SD card"), click("Close"), click("<BACK>")],
    "bip85_entropy_saved": NEW_KEY + BIP85 + [click("Raw entropy (16-64 bytes)"), digits("1"), OK,
                                              digits("32"), OK, click("Save to SD card"), click("Close"), click("<BACK>")],
    # the same way with the index left at its default: the entry of the second screen is then
    # empty in every model (with an index typed, the spec model keeps its digits: another finding)
    "bip85_entropy_saved_default": NEW_KEY + BIP85 + [click("Raw entropy (16-64 bytes)"), OK,
                                                      digits("32"), OK, click("Save to SD card"), click("Close"), click("<BACK>")],
    # the rows of the same shape that a scan of the tables found beyond the eight: a finding of its own
    "bip85_mnemonic_qr": NEW_KEY + BIP85 + [click("12-word mnemonic"), digits("1"), OK, click("Show QR code"),
                                            click("Close"), click("<BACK>")],
    "flash_key_saved": NEW_KEY + [click("Settings"), click("Flash & SD card storage"), click("Save key"),
                                  click("Internal flash"), text("My key"), click("<DONE>"), click("OK"),
                                  click("<BACK>"), click("<BACK>")],
    "flash_key_deleted": NEW_KEY + [click("Settings"), click("Flash & SD card storage"), click("Save key"),
                                    click("Internal flash"), text("My key"), click("<DONE>"), click("OK"),
                                    click("Delete key"), click("My key"), click("OK"), click("<BACK>"), click("<BACK>")],
    "xpubs_create_wallet_back": NEW_KEY + [click("Master public keys"), click("Single key"), click("Create wallet"),
                                           click("Legacy"), click("<BACK>"), click("<BACK>")],
    "xpubs_type_menu_back": NEW_KEY + [click("Master public keys"), click("Single key"), click("Create wallet"),
                                        click("<BACK>"), click("<BACK>")],
    # the same chain walked to its end: the wallet is made, and the way back from its confirmation
    "xpubs_wallet_created": NEW_KEY + [click("Master public keys"), click("Single key"), click("Create wallet"),
                                       click("Legacy"), text("My wallet"), click("<DONE>"), click("Confirm"),
                                       click("<BACK>")],
    # the recovery phrase after the alert of a save in plaintext (#177)
    "mnemonic_saved": NEW_KEY + [click("Settings"), click("Show recovery phrase"), click("Confirm"), {"do": "pin", "value": "1234"},
                                 click("Save to SD card (plaintext)"), click("Confirm"), click("<BACK>"), click("OK"),
                                 click("<BACK>")],
}


def story_step(st, snap):
    if st["do"] == "key":
        kv = key_name(st["value"])
        s = {"action": "click", "label": kv} if len(kv) > 1 else {"action": "key", "value": kv}
    elif st["do"] == "click":
        s = {"action": "click", "label": st["label"]}
    elif st["do"] == "digits":
        s = {"action": "digits", "value": st["value"]}
    elif st["do"] == "text":
        s = {"action": "text", "value": st["value"]}
    elif st["do"] == "pin":
        s = {"action": "pin", "value": st["value"]}
    s["expect"] = C.expect_from(snap)
    return s


def exact(snap, label):
    """The label as the simulator shows it (with its glyph), for a label given without or with it."""
    want = normalize_label(alias(key_name(label)))
    for b in snap.get("buttons", []):
        if normalize_label(b.get("text", "")) == want:
            return b["text"]
    raise AssertionError(f"no button {label!r} on {C.short(snap)}: {[b.get('text') for b in snap.get('buttons', [])][:14]}")


def record(name, path):
    d = DeviceSession(target="legacy_sim", fresh=True, artifacts=str(out / "sessions"))
    try:
        boot = [d.current_screen(timeout=90)]
        d.enter_pin(C.PIN)
        boot.append(C.observe(d))
        d.enter_pin(C.PIN)
        boot.append(C.observe(d, quiet=1.2))
        steps = [{"action": "pin", "value": C.PIN, "expect": C.expect_from(boot[1])},
                 {"action": "pin", "value": C.PIN, "expect": C.expect_from(boot[2])}]
        print(f"[{name}] boot: {C.short(boot[1])} buttons={[b['text'] for b in boot[1].get('buttons', [])]}")
        print(f"[{name}]        {C.short(boot[2])} buttons={[b['text'] for b in boot[2].get('buttons', [])]}")
        snaps = [C.trim(boot[1]), C.trim(boot[2])]
        snap = boot[2]
        for i, st in enumerate(path):
            if st["do"] == "click":
                label = exact(snap, st["label"])
                d.click(label)
                st = dict(st, label=label)
            elif st["do"] == "key":
                d.press_key(st["value"])
            elif st["do"] == "digits":
                d.enter_digits(st["value"])
            elif st["do"] == "text":
                d.type_text(st["value"])
            elif st["do"] == "pin":
                d.enter_pin(C.PIN)
            snap = C.observe(d, quiet=1.0)
            snaps.append(C.trim(snap))
            steps.append(story_step(st, snap))
            print(f"[{name}] {i + 1:2d}. {st['do']:6s} {json.dumps(st.get('label') or st.get('value'), ensure_ascii=False):34s} -> "
                  f"{C.short(snap)} buttons={json.dumps([b['text'] for b in snap.get('buttons', []) if not b.get('key')], ensure_ascii=False)}")
        return {"id": f"wayback.{name}", "steps": steps, "snaps": snaps}
    finally:
        d.close()


stories = {}
for name in (wanted or list(PATHS)):
    try:
        stories[name] = record(name, PATHS[name])
    except Exception as e:  # noqa: BLE001
        print(f"[{name}] FAILED: {type(e).__name__}: {str(e)[:400]}")
old = json.loads((out / "record.json").read_text()) if (out / "record.json").exists() else {}
old.update(stories)
(out / "record.json").write_text(json.dumps(old, ensure_ascii=False, indent=1))
print("recorded:", ", ".join(stories), "| failed:", ", ".join(n for n in (wanted or PATHS) if n not in stories) or "none")
