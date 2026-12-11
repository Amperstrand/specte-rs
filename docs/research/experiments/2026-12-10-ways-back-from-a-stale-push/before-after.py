#!/usr/bin/env python3
"""The nine stories of the ways back, replayed in the spec model with the rows as they are in the
checkout (after) and with the push put back on the eight rows (before).

  .venv/bin/python docs/research/experiments/2026-12-10-ways-back-from-a-stale-push/before-after.py
"""
import copy
import sys
from pathlib import Path

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT / "python"))
sys.path.insert(0, str(ROOT / "tools"))

import validate_spec as V  # noqa: E402
from specter_harness.spec import load_spec  # noqa: E402

ROWS = [("bip85.mnemonic", "alert.bip85_saved", "bip85.menu"), ("bip85.wif", "alert.bip85_saved", "bip85.menu"),
        ("bip85.xprv", "alert.bip85_saved", "bip85.menu"), ("bip85.entropy", "alert.bip85_saved", "bip85.menu"),
        ("prompt.mnemonic_sd_warning", "alert.mnemonic_saved", "mnemonic.export"),
        ("wallet.address", "wallet.rename", "wallets.list"), ("wallet.menu", "wallet.rename", "wallets.list"),
        ("wallet.menu", "prompt.wallet_delete", "wallets.list")]

spec = load_spec()
assert all(t.get("push") is None for f, to, _ in ROWS for t in spec["transitions"] if t["from"] == f and t.get("to") == to)
before = copy.deepcopy(spec)
for f, to, push in ROWS:
    for t in before["transitions"]:
        if t["from"] == f and t.get("to") == to:
            t["push"] = push
stories = [s for s in spec["stories"] if s["id"].startswith("ways_back.")]
for label, sp in (("before (the rows of main)", before), ("after (the eight rows without a push)", spec)):
    print(f"== {label}")
    failed = 0
    for s in stories:
        errs = V.replay(sp, s)
        last = len(s["steps"]) - 1
        where = sorted({int(e.split(":")[0].split()[1]) for e in errs if e.startswith("step ")})
        failed += bool(errs)
        print(f"  {s['id']:38s} {'ok' if not errs else 'FAIL at step ' + ', '.join(str(w) for w in where) + f' of {last}'}")
        for e in errs[:2]:
            print(f"      {e[:150]}")
    print(f"  stories failed: {failed}/{len(stories)}")
