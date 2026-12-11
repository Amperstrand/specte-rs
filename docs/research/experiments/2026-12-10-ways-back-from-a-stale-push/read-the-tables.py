#!/usr/bin/env python3
"""Every row of the flows that pushes a name which may be on top of the stack while the screen
it starts from is shown: read from the tables alone. Such a row makes the `$pop` of the way
back take its own name and leave the first, so the screen under shows twice.

A row from S to T that pushes P is named when
  - P is other than S, and P may be on top of the stack on S: the least fixpoint of "a row
    that pushes P brings P to its screen; a row that pushes nothing leaves on top what is on
    top of the stack of the screen it starts from";
  - every `$pop` way out of T has depth 1;
  - P has a `$pop` way out, and each of them has depth 1.

  .venv/bin/python read-the-tables.py [main]        from the root of a checkout

With `main`, the eight pushes of #177 and #132 are put back first.
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT / "python"))

from specter_harness.spec import load_spec  # noqa: E402

spec = load_spec()
mode = sys.argv[1] if len(sys.argv) > 1 else "tree"
OLD = [("bip85.mnemonic", "alert.bip85_saved", "bip85.menu"), ("bip85.wif", "alert.bip85_saved", "bip85.menu"),
       ("bip85.xprv", "alert.bip85_saved", "bip85.menu"), ("bip85.entropy", "alert.bip85_saved", "bip85.menu"),
       ("prompt.mnemonic_sd_warning", "alert.mnemonic_saved", "mnemonic.export"),
       ("wallet.address", "wallet.rename", "wallets.list"), ("wallet.menu", "wallet.rename", "wallets.list"),
       ("wallet.menu", "prompt.wallet_delete", "wallets.list")]
if mode == "main":
    for f, to, push in OLD:
        for t in spec["transitions"]:
            if t["from"] == f and t.get("to") == to:
                t["push"] = push
rows = spec["transitions"]


def depth_of(t):
    d = t.get("depth", 1)
    return d if isinstance(d, int) else 1


# the names that may be on top of the stack while a screen is shown
top = {s: set() for s in spec["states"]}
changed, rounds = True, 0
while changed and rounds < 50:
    changed, rounds = False, rounds + 1
    for t in rows:
        to = t.get("to")
        if not to or to.startswith("$") or to == "error" or to not in top:
            continue
        if t.get("push"):
            add = {t["from"] if t["push"] == "$from" else t["push"]}
        else:
            add = set(top[t["from"]])
        if not add <= top[to]:
            top[to] |= add
            changed = True

pops = {}
for t in rows:
    if t.get("to") == "$pop":
        pops.setdefault(t["from"], []).append(t)


def place(t):
    """file and line of a row in the tables."""
    path = ROOT / "spec" / "flows" / t["file"]
    if not path.exists():
        return "?"
    text = path.read_text(encoding="utf-8")
    arg = json.dumps(t.get("arg"), ensure_ascii=False)
    for m in re.finditer('"from": "%s"' % re.escape(t["from"]), text):
        block = text[m.start(): text.find('"source"', m.start())]
        if '"to": "%s"' % t.get("to") in block and '"arg": %s' % arg in block:
            return "spec/flows/%s:%d" % (t["file"], text.count("\n", 0, m.start()) + 1)
    return "spec/flows/" + t["file"] + ":?"


print(f"== rows that push a name that may be on top of the stack on the screen they start from ({mode})")
found = []
for t in rows:
    p, s, to = t.get("push"), t["from"], t.get("to")
    if not p or p in ("$from", s) or to not in spec["states"] or p not in top[s]:
        continue
    if not pops.get(to) or any(depth_of(o) != 1 for o in pops[to]):
        continue
    if not pops.get(p) or any(depth_of(o) != 1 for o in pops[p]):
        continue
    found.append(t)
for t in sorted(found, key=lambda t: (place(t), t["from"], str(t.get("arg")))):
    print(f"   {place(t):26s} {t['from']:22s} -> {str(t['to']):20s} {str(t.get('arg'))[:30]:32s} pushes {t['push']}")
print(f"   {len(found)} rows")
