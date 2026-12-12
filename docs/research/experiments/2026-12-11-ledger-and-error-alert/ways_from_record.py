#!/usr/bin/env python3
"""The ways record_errors.py recorded, in the shape of a story of spec/stories, for the two models.

  python3 ways_from_record.py <the dir that holds absent/record.json and present/record.json> <out.json>

Nothing of a screen but what a tap names and what the legacy answered stays in the file: the
public key the simulator shows and the words of the PIN screen are left out. The file is read by
tools/specgen/test_errors.py and rust/model/tests/errors.rs. It is not a suite of spec/stories:
the Robot suites run every story on every executor, and on `main` only the legacy simulator can be
without a card (SPECTER_LEGACY_SD=absent), so the ways that need no card are replayed here, in
the spec model and in the Rust model, with the variables of their setup.
"""
import json
import sys
from pathlib import Path

I, OUT = Path(sys.argv[1]), Path(sys.argv[2])
RECORDED = "2026-12-11"

TITLES = {
    "xpub_saved_without_a_card": "The master public key of the single key, saved without a card: the alert 'Error!' with the traceback of the legacy, OK, the main menu",
    "xpubs_saved_without_a_card": "Every public key of the account, saved in plaintext without a card: the alert 'Application error', OK, the main menu",
    "mnemonic_saved_without_a_card": "The recovery phrase saved in plaintext without a card: the alert 'Keystore error', OK, the main menu",
    "mnemonic_saved_without_a_card_in_the_settings": "The recovery phrase saved in plaintext without a card after a network was selected: the alert 'Keystore error', OK, the settings menu",
    "wallet_saved_without_a_card": "The descriptor of the wallet, to be saved without a card: the legacy keeps the button inactive and the tap does nothing",
    "sd_file_without_a_card": "A file of the card opened without a card: the alert 'Host error', OK, the main menu",
    "sd_file_without_a_key_without_a_card": "A file of the card opened for an import, without a key and without a card: the alert 'Host error', OK, the init menu",
    "sd_file_with_no_matching_file": "A file of the card opened with no file that matches: the alert 'Host error', OK, the main menu",
    "sd_file_with_no_matching_file_without_a_key": "A file of the card opened for an import, without a key and with no file that matches: the alert 'Host error', OK, the init menu",
}
ORDER = list(TITLES)
READ = {"screen", "title", "title_prefix", "note", "note_prefix", "buttons", "message"}

ways, legacy = [], None
for run in ("absent", "present"):
    for name, r in json.loads((I / run / "record.json").read_text()).items():
        ident = r["identity"]
        this = {"commit": ident["application"]["commit"], "code": ident["code"], "binary_sha256": ident["binary"]["sha256"]}
        legacy = legacy or this
        assert this == legacy, (this, legacy)
        assert ident["sd"] == run, (name, ident["sd"])
        for st in r["steps"]:
            unknown = set(st.get("expect", {})) - READ
            assert not unknown, (name, unknown)
        way = {"id": f"errors.{name}", "title": TITLES[name], "card": run,
               "setup": {"state": "boot", "vars": {"network": "regtest"}},
               "steps": r["steps"]}
        if run == "absent":
            way["setup"]["vars"]["sd_absent"] = True
        if r.get("refused"):
            way["refused"] = {"label": r["refused"]["label"], "answer": r["refused"]["answer"],
                              "buttons": [[b["text"], bool(b.get("ina"))] for b in r["refused"]["screen"]["buttons"]]}
            # the tap the legacy refused is no step: the way stops on the menu that has the button
        ways.append(way)
assert [w["id"][7:] for w in ways] == ORDER, [w["id"] for w in ways]
out = {
    "$comment": "The ways record_errors.py recorded on the legacy simulator on " + RECORDED + ", one file per run of the "
                "card, in the shape of a story of spec/stories: every `expect` is what the simulator sent after the step "
                "(`expect_from` of tools/crawl_legacy.py), and on the alert its message. `sd_absent` in the setup is how a "
                "model of `main` is told that the device has no card (the rows that read it say so). The last story is the "
                "tap the legacy refuses: its button is inactive without a card, and that is the record, not a step. The "
                "file is replayed in the spec model and in the Rust model by tools/specgen/test_errors.py and "
                "rust/model/tests/errors.rs; it is not a suite of spec/stories, for the Robot suites run every story on "
                "every executor, and only the legacy simulator can be without a card.",
    "legacy": dict(legacy, recorded=RECORDED, simulator="the unix build of the legacy, SPECTER_LEGACY_CODE=frozen, "
                 "SPECTER_LEGACY_SD=absent for the ways whose `card` is `absent`"),
    "ways": ways,
}
OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n")
print("wrote", OUT, f"({len(ways)} ways)")
for w in ways:
    alerts = [i for i, st in enumerate(w["steps"]) if st.get("expect", {}).get("screen") == "alert"]
    print(f"  {w['id']:58s} card {w['card']:7s} {len(w['steps']):2d} steps, alert at {alerts}, refused {'yes' if w.get('refused') else 'no'}")
