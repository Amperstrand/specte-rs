#!/usr/bin/env python3
"""Add the four stories of #188 to spec/stories/ways_back_v1.json, from the recordings of record.py.

  .venv/bin/python docs/research/experiments/2026-12-10-the-seven-other-rows/make-stories.py

from the root of a checkout. The recordings are in record-legacy-the-six-ways.json, beside it.

Every `expect` is what the legacy simulator sent after the step. The four ways back are among those
of the seven other rows that push a name already on the stack (#188): the QR alert of BIP-85, the
storage on flash after a save, and the chain of the creation of a wallet from the screen of a
master public key (Back on the name screen, Back on the menu of the types).
Idempotent: the four stories are replaced, the nine of #177 and #132 are left as they are.

Two ways are recorded and are not stories, because the two models cannot walk them (each is a
finding of its own): the delete of a key on flash (flash_key_deleted), since the models list the
wallets where the legacy lists the saved key files; and the wallet made at the end of the chain
(xpubs_wallet_created), since the guard of the row that takes Done names `new wallet name`, a
name with spaces that no model reads. The row of the first is held by the tests of the tables in
both models, and its way by tools/specgen/test_ways_back.py with the selection taken as the
model takes it; the row of the second is held by the tests of the tables in both models.
"""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = Path.cwd()
rec = json.loads((HERE / "record-legacy-the-six-ways.json").read_text(encoding="utf-8"))["paths"]

META = {
    "bip85_mnemonic_qr": ("ways_back.bip85_qr",
                          "BIP-85 mnemonic: Close on the QR alert shows the menu of derivation once; Back reaches the main menu",
                          ["ways_back", "bip85"]),
    "flash_key_saved": ("ways_back.flash_key_stored",
                        "Flash storage: OK on the alert of the save shows the storage menu once; Back reaches the settings",
                        ["ways_back", "storage"]),
    "xpubs_create_wallet_back": ("ways_back.xpubs_name_input_back",
                                 "Master public keys: Back on the name screen of a new wallet shows the menu of the keys once, "
                                 "without the screen of the key and the menu of the types; Back reaches the main menu",
                                 ["ways_back", "xpubs"]),
    "xpubs_type_menu_back": ("ways_back.xpubs_type_menu_back",
                             "Master public keys: Back on the menu of the types of a new wallet shows the menu of the keys once, "
                             "without the screen of the key; Back reaches the main menu",
                             ["ways_back", "xpubs"]),
}
assert set(META) < set(rec), (set(rec), set(META))

path = ROOT / "spec" / "stories" / "ways_back_v1.json"
doc = json.loads(path.read_text(encoding="utf-8"))
new_ids = {m[0] for m in META.values()} | {"ways_back.flash_key_deleted", "ways_back.xpubs_wallet_created"}   # recorded, not stories: the docstring
kept = [s for s in doc["stories"] if s["id"] not in new_ids]
added = []
for name in META:
    r = rec[name]
    sid, title, tags = META[name]
    steps = []
    for st in r["steps"]:
        st = {k: v for k, v in st.items() if k != "value" or st["action"] != "click"}
        if st["action"] in ("digits", "text"):
            # the screen does not change while digits or letters are typed: the legacy sends no event for it
            st.pop("expect", None)
        steps.append(st)
    assert steps[-1]["expect"].get("title"), name
    added.append({"id": sid, "title": title, "tags": tags,
                  "setup": {"state": "boot", "vars": {"network": "regtest"}}, "steps": steps})

doc["stories"] = kept + added
doc["$comment"] = (
    "Hand-written stories (2026-12-10) for the ways back on which the port showed a screen twice. "
    "Eight rows of the flows pushed a name that was on the stack already (#177, #132), and seven more do (#188), "
    "so the `$pop` of the way back took the second name and left the first. Every expectation is the legacy "
    "simulator's own output: each path was driven on the simulator and each `expect` is what it sent after the "
    "step (`expect_from` of tools/crawl_legacy.py), on 2026-12-10. Change a step only with a new recording. "
    "The way back from the name screen entered by the `title` row of the address screen is not here: the "
    "simulators have no button for it, and tools/specgen/test_ways_back.py holds it in the spec model.")
doc["description"] = (
    "The ways back that showed a screen twice: the wallets list after the rename of a wallet or the prompt of "
    "its delete, the menu of BIP-85 after an alert of a save or after its QR alert, the recovery phrase after "
    "the alert of a save in plaintext, the storage on flash after an alert of a save or of a delete, and the "
    "menu of the master public keys after the creation of a wallet from the screen of a key.")
path.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print("stories: %d (kept %d of #177 and #132, written %d of #188) | steps of the new ones: %s"
      % (len(doc["stories"]), len(kept), len(added), [len(s["steps"]) for s in added]))
