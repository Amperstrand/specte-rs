#!/usr/bin/env python3
"""Story-trace differential between executors.

usage: tracecmp.py <suite> <execA> <execB> [<execC>]     (exec: spec rust legacy)
Levels: strict = raw normalized JSON; L2 = action sequence + (screen, title) sequence after
collapsing consecutive repeats; L3 = L2 plus buttons, where a superset on either side is accepted
(the legacy simulator registers the PIN keypad as buttons, the models do not).
"""

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

OUT = Path("/tmp/opencode/specte-research/out/cd")
EXECS = {"spec": "spec", "rust": "rust_sim", "legacy": "legacy_sim"}


def load(suite):
    d = defaultdict(lambda: defaultdict(dict))  # exec -> run -> {test: steps}
    for p in sorted(OUT.glob("robot-*")):
        if not (p / "run.json").exists():
            continue
        rec = json.loads((p / "run.json").read_text())
        if rec["suite"] != suite:
            continue
        ex = {v: k for k, v in EXECS.items()}[rec["target"]]
        for f in (p / "traces" / rec["target"]).glob("*.json"):
            d[ex][rec["n"]][f.stem] = json.loads(f.read_text())["steps"]
    return d


def key(s, buttons=True):
    if s.get("step") == "action":
        return ("action", json.dumps({k: v for k, v in s.items() if k != "step"}, sort_keys=True, ensure_ascii=False))
    k = ("screen", s.get("screen"), (s.get("title") or "").strip())
    return k + (frozenset(s.get("buttons") or []),) if buttons else k


def path(steps, buttons=True):
    out = []
    for s in steps:
        k = key(s, buttons)
        if not out or out[-1] != k:
            out.append(k)
    return out


def cmp_path(a, b):
    """(ok, index, reason, n_superset_steps, supersets)"""
    sup = Counter()
    for i in range(max(len(a), len(b))):
        if i >= len(a) or i >= len(b):
            return False, i, f"length differs ({len(a)} vs {len(b)} after collapsing repeats)", sum(sup.values()), sup
        x, y = a[i], b[i]
        if x[:3] != y[:3]:
            return False, i, f"{x[0]} {x[1:]!r} vs {y[1:]!r}", sum(sup.values()), sup
        if len(x) > 3 and x[0] == "screen" and x[3] != y[3]:
            if x[3] <= y[3]:
                sup["b"] += 1
            elif y[3] <= x[3]:
                sup["a"] += 1
            else:
                return False, i, f"buttons {sorted(y[3] - x[3])} only in B, {sorted(x[3] - y[3])} only in A", \
                    sum(sup.values()), sup
    return True, None, "", sum(sup.values()), sup


def main():
    suite = sys.argv[1]
    execs = sys.argv[2:]
    tr = load(suite)
    common = set.intersection(*({n for r in tr[e].values() for n in r} for e in execs))
    print(f"== {suite}: traces, {len(common)} tests common to {execs} (run 1 of each unless stated)")
    for i, a in enumerate(execs):
        for b in execs[i + 1:]:
            strict = l2 = l3 = 0
            ex2, ex3 = [], []
            fields = Counter()
            kinds = Counter()
            sup_total = Counter()
            for name in sorted(common):
                sa, sb = tr[a][1][name], tr[b][1][name]
                if sa == sb:
                    strict += 1
                for x, y in zip(sa, sb):
                    if x == y:
                        continue
                    for k in sorted(set(x) | set(y)):
                        if x.get(k) == y.get(k):
                            continue
                        fields[k] += 1
                        va, vb = x.get(k), y.get(k)
                        is_subset = (isinstance(va, list) and isinstance(vb, list)
                                     and (set(va) <= set(vb) or set(vb) <= set(va)))
                        if is_subset:
                            kinds[(k, "superset")] += 1
                        elif (va in (None, "") or vb in (None, "")) and str(va or "") == str(vb or ""):
                            kinds[(k, "None vs empty")] += 1
                        else:
                            kinds[(k, "other")] += 1
                ok2, i2, r2, _, _ = cmp_path(path(sa, False), path(sb, False))
                ok3, i3, r3, n3, s3 = cmp_path(path(sa), path(sb))
                l2 += ok2
                l3 += ok3
                sup_total.update(s3)
                if not ok2:
                    ex2.append(f"{name}: step {i2}: {r2[:230]}")
                elif not ok3:
                    ex3.append(f"{name}: step {i3}: {r3[:230]}")
            print(f"  {a} vs {b}: strict identical={strict} differ={len(common) - strict} | L2 path"
                  f" (actions + screen/title, repeats collapsed) identical={l2} differ={len(common) - l2} | L3"
                  f" (+buttons, superset accepted) identical={l3} differ={len(common) - l3}"
                  f" [button-superset steps: {a} wider in {sup_total['a']}, {b} wider in {sup_total['b']}]")
            print(f"     differing fields over all steps: {dict(fields.most_common(6))}")
            print(f"     kinds: {dict(kinds.most_common(8))}")
            for e in ex2[:5]:
                print(f"     L2 e.g. {e}")
            for e in ex3[:3]:
                print(f"     L3 e.g. {e}")
            # is the same test different in every run pair, or only in run 1?
            if len(tr[a]) > 1 and len(tr[b]) > 1:
                always = set()
                for ra in tr[a]:
                    for rb in tr[b]:
                        d = {n for n in common if tr[a][ra][n] != tr[b][rb][n]}
                        always = d if not always else always & d
                print(f"     tests differing strictly in every run pair ({len(tr[a])}x{len(tr[b])} runs): {len(always)}")
    for e in execs:
        if len(tr[e]) > 1:
            runs_ = sorted(tr[e])
            unstable = []
            for name in sorted(common):
                seqs = [tr[e][r][name] for r in runs_]
                if any(s != seqs[0] for s in seqs):
                    lens = [len(s) for s in seqs]
                    p = [path(s) for s in seqs]
                    same_path = all(cmp_path(p[0], q)[0] for q in p[1:])
                    unstable.append(f"{name}: steps={lens}, collapsed path {'same' if same_path else 'DIFFERENT'}"
                                    + ("" if same_path else f" ({cmp_path(p[0], next(q for q in p[1:] if not cmp_path(p[0], q)[0]))[2][:150]})"))
            print(f"  {e}: tests whose trace varies between its own {len(runs_)} runs: {len(unstable)}")
            for u in unstable[:8]:
                print(f"     {u}")


if __name__ == "__main__":
    main()
