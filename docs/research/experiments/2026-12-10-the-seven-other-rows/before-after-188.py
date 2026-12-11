#!/usr/bin/env python3
"""The ways of #188 in the spec model: the four stories with the rows of the checkout (after the
change) and with the push put back on the seven rows (before), and the two recorded ways that are
not stories, which the model cannot walk.

  .venv/bin/python before-after-188.py

The two that are not stories: the delete of a key on flash, because the models list the wallets
where the legacy lists the saved key files; and the wallet made at the end of the chain of the
master public keys, because the guard of the row that takes Done names `new wallet name`, a name
with spaces that no model reads. The table of the delete is held all the same: with its selection
taken as the model takes it, the way back shows the storage menu once.
"""
import copy
import json
import sys
from pathlib import Path

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT / "python"))
sys.path.insert(0, str(ROOT / "tools"))

import validate_spec as V  # noqa: E402
from specter_harness.spec import SpecModel, load_spec  # noqa: E402

ROWS = [("bip85.mnemonic", "bip85.qr", "bip85.menu"), ("storage.name", "alert.key_stored", "storage.flash"),
        ("prompt.file_exists", "alert.key_stored", "storage.flash"), ("storage.select_file", "alert.key_deleted", "storage.flash"),
        ("xpub.show", "xpubs.create_wallet", "xpubs.menu"), ("xpubs.create_wallet", "wallet.name_input", "xpubs.menu"),
        ("wallet.name_input", "wallet.confirm", "xpubs.menu")]
IDS = ["ways_back.bip85_qr", "ways_back.flash_key_stored", "ways_back.xpubs_name_input_back", "ways_back.xpubs_type_menu_back"]

spec = load_spec()
assert all(t.get("push") is None for f, to, _ in ROWS for t in spec["transitions"] if t["from"] == f and t.get("to") == to)
before = copy.deepcopy(spec)
for f, to, push in ROWS:
    for t in before["transitions"]:
        if t["from"] == f and t.get("to") == to:
            t["push"] = push
stories = [s for s in spec["stories"] if s["id"] in IDS]
assert len(stories) == len(IDS), [s["id"] for s in stories]


def recorded(name):
    """A recorded way as story steps (the way of make-stories-2.py), to be replayed as a story."""
    rec = json.loads((Path(__file__).resolve().parent / "record-legacy-the-six-ways.json").read_text(encoding="utf-8"))
    steps = []
    for st in rec["paths"][name]["steps"]:
        st = {k: v for k, v in st.items() if k != "value" or st["action"] != "click"}
        if st["action"] in ("digits", "text"):
            st.pop("expect", None)
        steps.append(st)
    return {"id": "recorded." + name, "title": name, "tags": [],
            "setup": {"state": "boot", "vars": {"network": "regtest"}}, "steps": steps}


for label, sp in (("before (the seven rows as they are on main)", before), ("after (the seven rows without a push)", spec)):
    print(f"== {label}")
    failed = 0
    for s in stories:
        errs = V.replay(sp, s)
        last = len(s["steps"]) - 1
        where = sorted({int(e.split(":")[0].split()[1]) for e in errs if e.startswith("step ")})
        failed += bool(errs)
        print(f"  {s['id']:36s} {'ok' if not errs else 'FAIL at step ' + ', '.join(str(w) for w in where) + f' of {last}'}")
        for e in errs[:3]:
            print(f"      {e[:170]}")
    print(f"  stories failed: {failed}/{len(stories)}")

print("== the two recorded ways that are not stories, with the rows without a push (the model cannot walk them)")
for name in ("flash_key_deleted", "xpubs_wallet_created"):
    errs = V.replay(spec, recorded(name))
    where = sorted({int(e.split(":")[0].split()[1]) for e in errs if e.startswith("step ")})
    print(f"  {name:22s} FAIL at step {', '.join(str(w) for w in where)}")
    for e in errs[:2]:
        print(f"      {e[:170]}")

print("== the delete of a key on flash, its selection taken as the model takes it (a `select` action)")
m = SpecModel(spec, start="boot", variables={"network": "regtest", "test_mnemonic": True})
for a in ({"do": "pin", "value": "1234"}, {"do": "pin", "value": "1234"}, {"do": "click", "label": "Generate new key"},
          {"do": "click", "label": "\uf00c Done"}, {"do": "click", "label": "Settings"},
          {"do": "click", "label": "Flash & SD card storage"}, {"do": "click", "label": "Delete key"}):
    m.act(a)
print(f"  on the screen of the files, the buttons the model shows: {[b.get('text') for b in m.snapshot()['buttons']]}  stack {m.stack}")
m.act({"do": "select", "label": "My key"})
print(f"  select -> {m.state}  stack {m.stack}")
m.act({"do": "click", "label": "OK"})
print(f"  OK      -> {m.state}  stack {m.stack}   (the storage menu is back, once)")
m.act({"do": "click", "label": "\uf053 Back"})
print(f"  Back    -> {m.state}  stack {m.stack}")
m.act({"do": "click", "label": "\uf053 Back"})
print(f"  Back    -> {m.state}  stack {m.stack}")
