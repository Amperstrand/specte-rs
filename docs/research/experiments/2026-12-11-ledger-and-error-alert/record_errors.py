#!/usr/bin/env python3
"""Record the alert of an error on the legacy simulator without a card (#194), and write each way as a story.

  SPECTER_LEGACY_SD=absent ~/specte-virt/bin/netns-exec .venv/bin/python \
      docs/research/experiments/2026-12-11-ledger-and-error-alert/record_errors.py <out dir> [path names]

Run it twice, once with the card of the simulator absent (SPECTER_LEGACY_SD=absent) and once with
it present: each way says which card it needs, and a way is recorded only in the run whose card
it names. Without a card the saves of the legacy fail where they check for one. Every expectation
is what the simulator sent after the step (`expect_from` of tools/crawl_legacy.py, the crawler's
own rule), and, on the alert of an error, its message: the label of the alert, verbatim (the
traceback of an error the legacy did not expect included).
"""
import json
import os
import sys
from pathlib import Path

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT / "python"))
sys.path.insert(0, str(ROOT / "tools"))

import crawl_legacy as C  # noqa: E402
from specter_harness.device import DeviceSession, key_name  # noqa: E402
from specter_harness.spec import alias, normalize_label  # noqa: E402

CARD = os.environ.get("SPECTER_LEGACY_SD", "present")
if CARD not in ("absent", "present"):
    sys.exit(f"refused: SPECTER_LEGACY_SD names the card of the simulator: absent or present, not {CARD!r}")

out = Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)
wanted = sys.argv[2:]


def click(label):
    return {"do": "click", "label": label}


def pin():
    return {"do": "pin", "value": C.PIN}


NEW_KEY = [click("Generate new key"), click("<DONE>")]
OK = click("OK")

# each way with the card it needs
PATHS = {
    # ---- the card is absent: the saves fail where the legacy checks for one
    # a device with a key: the master public key of the single key. No check before the card is
    # opened (src/apps/xpubs/xpubs.py:300-304): an error the legacy does not expect, its traceback
    "xpub_saved_without_a_card": ("absent", NEW_KEY + [click("Master public keys"), click("Single key"),
                                                       click("Save to SD"), OK]),
    # a device with a key: every public key of the account (src/apps/xpubs/xpubs.py:150-151)
    "xpubs_saved_without_a_card": ("absent", NEW_KEY + [click("Master public keys"), click("Export all keys for this account"),
                                                       click("Specter-DIY (plaintext)"), OK]),
    # a device with a key: the recovery phrase in plaintext (src/keystore/ram.py:397-399)
    "mnemonic_saved_without_a_card": ("absent", NEW_KEY + [click("Settings"), click("Show recovery phrase"), click("Confirm"),
                                                           pin(), click("Save to SD card (plaintext)"), OK]),
    # the same, after an item of the settings is done (a network selected): the settings menu is
    # the current one then (src/specter.py:212-214)
    "mnemonic_saved_without_a_card_in_the_settings": ("absent", NEW_KEY + [
        click("Settings"), click("Switch network (Regtest)"), click("Regtest"),
        click("Show recovery phrase"), click("Confirm"), pin(), click("Save to SD card (plaintext)"), OK]),
    # a device with a key: the descriptor of the wallet. The button of the save is the one the
    # legacy greys out without a card (src/apps/wallets/wallet.py:70-73): the tap is refused by the
    # simulator, and that is the record
    "wallet_saved_without_a_card": ("absent", NEW_KEY + [click("Wallets"), click("Default"), click("<SETTINGS>"),
                                                         click("Export wallet descriptor"), click("Save to SD card")]),
    # a device with a key: a file of the card, and no card (src/hosts/sd.py:31-32)
    "sd_file_without_a_card": ("absent", NEW_KEY + [click("Open SD card file"), OK]),
    # a device without a key: a file of the card to import, and no card
    "sd_file_without_a_key_without_a_card": ("absent", [click("Import recovery phrase"), click("Open SD card file"), OK]),
    # ---- the card is present, as the simulator has it by default
    # a device with a key: a file of the card, and no file that matches (src/hosts/sd.py:80-81)
    "sd_file_with_no_matching_file": ("present", NEW_KEY + [click("Open SD card file"), OK]),
    # a device without a key: the same, from the menu of the import
    "sd_file_with_no_matching_file_without_a_key": ("present", [click("Import recovery phrase"), click("Open SD card file"), OK]),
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
    message = alert_message(snap)
    if message is not None:
        s["expect"]["message"] = message
    return s


def alert_message(snap: dict) -> str | None:
    """The message of an alert: its one label that is not its title, as the legacy shows it."""
    if snap.get("screen") != "Alert":
        return None
    rest = [lab for lab in snap.get("labels") or [] if lab != snap.get("title")]
    if len(rest) != 1:
        raise AssertionError(f"an alert with {len(rest)} labels beside its title: {rest!r}")
    return rest[0]


def exact(snap, label):
    """The label as the simulator shows it (with its glyph), for a label given without or with it."""
    want = normalize_label(alias(key_name(label)))
    for b in snap.get("buttons", []):
        if normalize_label(b.get("text", "")) == want:
            return b["text"]
    raise AssertionError(f"no button {label!r} on {C.short(snap)}: {[b.get('text') for b in snap.get('buttons', [])][:14]}")


def show(name, i, st, snap):
    buttons = [(b["text"] + (" [inactive]" if b.get("ina") else "")) for b in snap.get("buttons", []) if not b.get("key")]
    print(f"[{name}] {i + 1:2d}. {st['do']:6s} {json.dumps(st.get('label') or st.get('value'), ensure_ascii=False):36s} -> "
          f"{C.short(snap)} buttons={json.dumps(buttons, ensure_ascii=False)}")
    for lab in snap.get("labels") or []:
        print(f"[{name}]       label: {lab!r}")


def record(name, card, path):
    d = DeviceSession(target="legacy_sim", fresh=True, artifacts=str(out / "sessions"))
    try:
        identity = d._backend.identity_info
        if identity["sd"] != card:
            raise RuntimeError(f"the simulator has its card {identity['sd']}, the way needs it {card}")
        boot = [d.current_screen(timeout=90)]
        d.enter_pin(C.PIN)
        boot.append(C.observe(d))
        d.enter_pin(C.PIN)
        boot.append(C.observe(d, quiet=1.2))
        steps = [{"action": "pin", "value": C.PIN, "expect": C.expect_from(boot[1])},
                 {"action": "pin", "value": C.PIN, "expect": C.expect_from(boot[2])}]
        print(f"[{name}] simulator: commit {identity['application']['commit'][:7]}, code {identity['code']}, "
              f"card {identity['sd']}, binary {identity['binary']['sha256'][:12]}")
        print(f"[{name}] boot: {C.short(boot[1])} buttons={[b['text'] for b in boot[1].get('buttons', [])]}")
        print(f"[{name}]        {C.short(boot[2])} buttons={[b['text'] for b in boot[2].get('buttons', [])]}")
        snaps = [C.trim(boot[1]), C.trim(boot[2])]
        snap = boot[2]
        refused = None
        for i, st in enumerate(path):
            if st["do"] == "click":
                label = exact(snap, st["label"])
                st = dict(st, label=label)
            if st["do"] == "click" and next((b for b in snap.get("buttons", []) if b.get("text") == st["label"]), {}).get("ina"):
                # the button is inactive: the tap of the simulator is refused, as the finger of a user does nothing
                try:
                    d._cmd({"cmd": "click", "text": st["label"]}, retry_until_ready=False, timeout=3)
                except AssertionError as e:
                    refused = str(e)[:300]
                print(f"[{name}] {i + 1:2d}. click  {json.dumps(st['label'], ensure_ascii=False):36s} -> REFUSED: {refused}")
                after = C.observe(d, quiet=1.0)
                snaps.append(C.trim(after))
                return {"id": f"errors.{name}", "steps": steps, "snaps": snaps, "identity": identity,
                        "refused": {"label": st["label"], "answer": refused, "screen": C.trim(snap)}, "alive": C.short(after)}
            if st["do"] == "click":
                d.click(st["label"])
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
            show(name, i, st, snap)
        # the device answers still: one more screen request, the same screen
        again = d.current_screen(timeout=10)
        return {"id": f"errors.{name}", "steps": steps, "snaps": snaps, "identity": identity,
                "same_after": C.sid_of(again) == C.sid_of(snap)}
    finally:
        d.close()


print(f"the card of the simulator: {CARD}")
stories, failed = {}, []
for name in (wanted or list(PATHS)):
    card, path = PATHS[name]
    if card != CARD:
        print(f"[{name}] not in this run: the way needs its card {card}")
        continue
    try:
        stories[name] = record(name, card, path)
    except Exception as e:  # noqa: BLE001
        failed.append(name)
        print(f"[{name}] FAILED: {type(e).__name__}: {str(e)[:600]}")
old = json.loads((out / "record.json").read_text()) if (out / "record.json").exists() else {}
old.update(stories)
(out / "record.json").write_text(json.dumps(old, ensure_ascii=False, indent=1))
print("recorded:", ", ".join(stories) or "none", "| failed:", ", ".join(failed) or "none")
sys.exit(1 if failed else 0)
