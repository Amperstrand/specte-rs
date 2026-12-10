#!/usr/bin/env python3
"""The walk of every enabled button of every screen that a story of the gate tier reaches,
in the spec model, and the two symptoms of a stale entry on the stack:

  stay   a `$pop` of depth 1 lands on the screen it was taken on (Back/Close/OK changes nothing)
  own    after an action the top of the stack is the screen shown (the next `$pop` shows it again)

  .venv/bin/python explore.py [tree|main] [depth]      from the root of a checkout
"""
import copy
import json
import sys
from collections import deque
from pathlib import Path

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT / "python"))
sys.path.insert(0, str(ROOT / "tools"))

from specter_harness.spec import SpecError, SpecModel, load_spec  # noqa: E402

OLD = [("bip85.mnemonic", "alert.bip85_saved", "bip85.menu"), ("bip85.wif", "alert.bip85_saved", "bip85.menu"),
       ("bip85.xprv", "alert.bip85_saved", "bip85.menu"), ("bip85.entropy", "alert.bip85_saved", "bip85.menu"),
       ("prompt.mnemonic_sd_warning", "alert.mnemonic_saved", "mnemonic.export"),
       ("wallet.address", "wallet.rename", "wallets.list"), ("wallet.menu", "wallet.rename", "wallets.list"),
       ("wallet.menu", "prompt.wallet_delete", "wallets.list")]


def load(mode="tree"):
    """The spec of the tree, or with the tables of main (the eight pushes put back)."""
    spec = load_spec()
    if mode == "main":
        for f, to, push in OLD:
            for t in spec["transitions"]:
                if t["from"] == f and t.get("to") == to:
                    t["push"] = push
    return spec


def act(m, st):
    a = st.get("action")
    if a == "pin":
        return m.act_pin(st["value"])
    if a == "click":
        return m.act({"do": "click", "label": st["label"]})
    if a in ("text", "digits", "mnemonic"):
        return m.act({"do": a, "value": st["value"]})
    if a == "key":
        key = st["value"]
        try:
            return m.act({"do": "key", "value": key})
        except SpecError:
            return m.act({"do": "click", "label": key})
    return None


def at(spec, story, upto, cls=SpecModel):
    """The model after the first `upto` steps of the story, or None where a step is refused."""
    setup = story.get("setup", {})
    variables = dict(setup.get("vars", {}))
    variables["test_mnemonic"] = True
    m = cls(spec, start=setup.get("state", "boot"), variables=variables)
    for st in story["steps"][:upto]:
        try:
            act(m, st)
        except Exception:  # noqa: BLE001
            return None
    return m


def sig(m):
    return (json.dumps(m.vars, sort_keys=True, default=str), m.state, tuple(m.stack))


def clone(m):
    """The same model, apart from its spec and its trace: to act on without touching the original."""
    n = type(m).__new__(type(m))
    n.__dict__ = {k: (v if k == "spec" else copy.deepcopy(v)) for k, v in m.__dict__.items()}
    n.trace = n.trace[-1:]
    return n


def buttons(m):
    snap = m.snapshot()
    if snap.get("template") == "pin" or m.state.startswith("boot") or m.error:
        return []
    return [b["text"] for b in snap.get("buttons", []) if b.get("enabled", True) and b.get("text")]


def explore(spec, cls=SpecModel, depth=4):
    """Clicks every enabled button `depth` taps deep from every screen every story reaches."""
    seeds = {}
    for story in spec["stories"]:
        if "edge" in (story.get("tags") or []):
            continue
        for k in range(1, len(story["steps"]) + 1):
            m = at(spec, story, k, cls)
            if m is None or m.state.startswith("boot"):
                continue
            s = sig(m)
            if s not in seeds:
                seeds[s] = (story["id"], clone(m))
    stay, own = {}, {}
    queue = deque((s, depth, sid, ()) for s, (sid, _) in seeds.items())
    seen = dict.fromkeys(seeds, depth)
    acts = 0
    while queue and acts < 1500000:
        s, d, sid, path = queue.popleft()
        m = seeds[s][1]
        for label in buttons(m):
            mm = clone(m)
            try:
                row = mm._find_transition({"do": "click", "label": label})
            except SpecError:
                continue
            before = mm.state
            try:
                mm.act({"do": "click", "label": label})
            except SpecError:
                continue
            acts += 1
            shown = tuple(row.get(k) for k in ("from", "do", "arg", "to", "push"))
            if row.get("to") == "$pop" and mm.state == before and row.get("depth", 1) == 1:
                stay.setdefault(shown, set()).add((sid, path + (label,)))
            if mm.stack and mm.stack[-1] == mm.state:
                own.setdefault(shown, set()).add((sid, path + (label,), tuple(mm.stack)))
            s2 = sig(mm)
            if d > 1 and not mm.state.startswith("boot") and seen.get(s2, 0) < d - 1:
                seen[s2] = d - 1
                seeds[s2] = (sid, mm)
                queue.append((s2, d - 1, sid, path + (label,)))
    return stay, own, acts, len(seen)


def report(stay, own, acts, seen_n, depth):
    print(f"clicks: {acts}, screens with variables seen: {seen_n}, depth {depth}")
    print(f"\n== stay: a `$pop` of depth 1 that lands on the screen it was taken on  ({len(stay)} rows)")
    for r, paths in sorted(stay.items()):
        p = sorted(paths)[0]
        print(f"   {str(r[0]):22s} {str(r[2])[:30]:32s} -> {str(r[3]):22s} ({len(paths)} paths; e.g. {p[0]}: {' / '.join(p[1])[-150:]})")
    print(f"\n== own: after the action the top of the stack is the screen shown  ({len(own)} rows)")
    for r, paths in sorted(own.items()):
        p = sorted(paths)[0]
        print(f"   {str(r[0]):22s} {str(r[2])[:30]:32s} -> {str(r[3]):22s} push={r[4]} (e.g. {p[0]}: {' / '.join(p[1])[-110:]} | stack {p[2]})")


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "tree"
    report(*explore(load(mode), depth=int(sys.argv[2]) if len(sys.argv) > 2 else 4), depth=int(sys.argv[2]) if len(sys.argv) > 2 else 4)
