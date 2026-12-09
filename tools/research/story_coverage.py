#!/usr/bin/env python3
"""Transitions of spec/flows that one story of the generated Robot suites fires (EXP-E).

  python3 tools/research/story_coverage.py crawl.001       # one test of a generated suite, in full
  python3 tools/research/story_coverage.py --pick         # the test with the most steps, in full
  python3 tools/research/story_coverage.py --all          # one line per test of both suites
  python3 tools/research/story_coverage.py --all --json   # the same, machine-readable
  python3 tools/research/story_coverage.py --gaps          # rows against keys: what nothing fires, what a key hides

Replays a story through the spec model with the recorder of tools/coverage.py (Recording,
key, hardware_transition) and validate_spec.replay. tools/coverage.py is imported, never
changed: it reports the union of all stories; this script reports one test of
tests/robot/generated and names the flow file (spec/flows/<file>) each fired transition
comes from.

A transition is counted twice: by its index in the compiled spec (distinct transitions) and
by the key coverage.py uses, (from, do, arg). Two transitions that share a key are one for
coverage.py and two here. The model adds a `_flags` key to the row it fires; it is dropped
before the row is matched to the compiled spec. Nothing is written and no device is started.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "python"))
sys.path.insert(0, str(ROOT / "tools"))

import coverage  # noqa: E402
import validate_spec  # noqa: E402
from specter_harness.spec import load_spec  # noqa: E402

SUITES = sorted((ROOT / "tests" / "robot" / "generated").glob("*.robot"))


def test_names(robot_file: Path) -> list[str]:
    """Test case names of a Robot file: the unindented lines of the Test Cases table."""
    names: list[str] = []
    in_cases = False
    for line in robot_file.read_text(encoding="utf-8").splitlines():
        if line.startswith("***"):
            in_cases = line.startswith("*** Test Cases")
            continue
        if in_cases and line[:1] not in ("", " ", "\t", "#"):
            names.append(line.strip())
    return names


def frozen(t: dict) -> str:
    """A transition without the `_flags` key the model writes into the row it fires."""
    return json.dumps({k: v for k, v in t.items() if k != "_flags"}, sort_keys=True)


def replay_story(spec: dict, story: dict) -> tuple[list, list]:
    recs: list = []

    def factory(*a, **k):
        m = coverage.Recording(*a, **k)
        m.fired = recs
        return m

    orig = validate_spec.SpecModel
    validate_spec.SpecModel = factory
    try:
        errors = validate_spec.replay(spec, story)
    finally:
        validate_spec.SpecModel = orig
    return recs, list(errors)


def measure(spec: dict, by_json: dict, story: dict) -> dict:
    recs, errors = replay_story(spec, story)
    tr = spec["transitions"]
    got = [by_json.get(frozen(t)) for t in recs]
    unmatched = sum(1 for g in got if g is None)
    counts = Counter(g for g in got if g is not None)
    uniq = sorted(counts)
    hw = {i for i in uniq if coverage.hardware_transition(tr[i], spec["states"])}
    states = {"boot"}
    for i in uniq:
        for nxt in (tr[i].get("to"), tr[i].get("push")):
            if nxt and not str(nxt).startswith("$"):
                states.add(nxt)
        states.add(tr[i]["from"])
    return {
        "suite": suite_of(story),
        "id": story["id"],
        "file": story.get("file"),
        "steps": len(story["steps"]),
        "fired_occurrences": len(recs),
        "transitions_distinct": len(uniq),
        "keys_distinct": len({coverage.key(tr[i]) for i in uniq}),
        "unmatched": unmatched,
        "simulator_testable": len(uniq) - len(hw),
        "hardware": len(hw),
        "states": len(states),
        "replay_errors": errors,
        "by_file": dict(sorted(Counter(tr[i]["file"] for i in uniq).items())),
        "fired": [{"index": i, "times": counts[i]} for i in uniq],
    }


def union_of(tr: list, spec: dict, idxs: list) -> dict:
    """Distinct transitions, keys and classes of a set of transition indexes."""
    hw = sum(1 for i in idxs if coverage.hardware_transition(tr[i], spec["states"]))
    return {"transitions_distinct": len(idxs),
            "keys_distinct": len({coverage.key(tr[i]) for i in idxs}),
            "simulator_testable": len(idxs) - hw, "hardware": hw,
            "by_file": dict(sorted(Counter(tr[i]["file"] for i in idxs).items()))}


_SUITES_OF: dict[str, str] = {}


def suite_of(story: dict) -> str:
    return _SUITES_OF.get(story["id"], "?")


def load_all(spec: dict) -> list[tuple[str, str, dict | None]]:
    rows: list[tuple[str, str, dict | None]] = []
    for suite in SUITES:
        by_id = {s["id"]: s for s in spec["stories"]}
        for name in test_names(suite):
            rows.append((suite.name, name, by_id.get(name)))
    return rows


def main() -> int:
    ap = argparse.ArgumentParser(description="Transitions one test of the generated suites fires")
    ap.add_argument("story", nargs="?", help="test case name (it is the story id)")
    ap.add_argument("--all", action="store_true", help="one line per test of both suites")
    ap.add_argument("--pick", action="store_true",
                    help="the test with the most steps among those that replay without error")
    ap.add_argument("--gaps", action="store_true",
                    help="rows by key and by index: what the 55 tests fire, what nothing fires, what a shared key hides")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    spec = load_spec()
    tr = spec["transitions"]
    by_json = {frozen(t): i for i, t in enumerate(tr)}
    for suite in SUITES:
        for name in test_names(suite):
            _SUITES_OF.setdefault(name, suite.name)
    rows = load_all(spec)
    have = [(s, n, st) for s, n, st in rows if st is not None]
    missing = [(s, n) for s, n, st in rows if st is None]  # (suite, test name)

    out: dict = {}
    if args.all:
        res = [measure(spec, by_json, st) for _, _, st in have]
        out["suites"] = {s: {"tests": sum(1 for x in rows if x[0] == s),
                             "tests_without_story": [n for x in missing if x[0] == s]}
                         for s in sorted({r[0] for r in rows})}
        out["tests"] = res
        out["transitions_total"] = len(tr)
        out["keys_total"] = len({coverage.key(t) for t in tr})
        gen_ids = {r["id"] for r in res}
        union = sorted({f["index"] for r in res for f in r["fired"]})
        out["union_generated_suites"] = union_of(tr, spec, union)
        rest = [measure(spec, by_json, st) for st in spec["stories"] if st["id"] not in gen_ids]
        out["other_stories"] = len(rest)
        out["union_all_stories"] = union_of(tr, spec, sorted(set(union) | {f["index"] for r in rest for f in r["fired"]}))
        if not args.json:
            print(f"compiled spec: {len(tr)} transitions, {out['keys_total']} distinct keys (from, do, arg); "
                  f"{len(spec['stories'])} stories; generated suites: "
                  + ", ".join(f"{Path(s).name} {v['tests']} tests" for s, v in out["suites"].items()))
            print(f"{'suite':<18} {'test':<22} {'steps':>5} {'fired':>5} {'dist':>4} {'keys':>4} {'sim':>4} {'hw':>3} {'st':>3}  errors  by file")
            for r in res:
                err = "none" if not r["replay_errors"] else r["replay_errors"][0][:50]
                files = " ".join(f"{k.replace('.json', '')}:{v}" for k, v in r["by_file"].items())
                print(f"{r['suite']:<18} {r['id']:<22} {r['steps']:>5} {r['fired_occurrences']:>5} "
                      f"{r['transitions_distinct']:>4} {r['keys_distinct']:>4} {r['simulator_testable']:>4} "
                      f"{r['hardware']:>3} {r['states']:>3}  {err[:40]:<40} {files}")
            for s, n in missing:
                print(f"{s:<18} {n:<22} no story with this id in the compiled spec")
            for label, key in ((f"union of the {len(res)} tests of the generated suites", "union_generated_suites"),
                               (f"union of all {len(res) + len(rest)} stories", "union_all_stories")):
                u = out[key]
                files = " ".join(f"{k.replace('.json', '')}:{v}" for k, v in u["by_file"].items())
                print(f"{label}: {u['transitions_distinct']} distinct transitions ({u['keys_distinct']} keys), "
                      f"{u['simulator_testable']} simulator-testable, {u['hardware']} hardware; by file: {files}")

    if args.gaps:
        gen_ids = {n for _, n, st in have}
        matched = sum(1 for st in spec["stories"] if st["id"] in gen_ids)
        fg, fa = set(), set()
        for st in spec["stories"]:
            idx = {f["index"] for f in measure(spec, by_json, st)["fired"]}
            fa |= idx
            if st["id"] in gen_ids:
                fg |= idx
        hw_keys = {coverage.key(t) for t in tr if coverage.hardware_transition(t, spec["states"])}
        sim_keys = {coverage.key(t) for t in tr} - hw_keys
        kgen = {coverage.key(tr[i]) for i in fg}
        kall = {coverage.key(tr[i]) for i in fa}
        never = [i for i in range(len(tr)) if i not in fa]
        hidden = [i for i in never if coverage.key(tr[i]) in kall]
        listed = [i for i in never if coverage.key(tr[i]) not in kall]
        sets = {"all_rows": list(range(len(tr))), "fired_generated": sorted(fg), "fired_all": sorted(fa),
                "never_fired_key_unexercised": listed, "never_fired_key_exercised": hidden}
        out["gaps"] = {"stories_matched_to_generated_tests": matched, "keys_total": len(sim_keys) + len(hw_keys),
                       "simulator_testable_keys": len(sim_keys),
                       "keys_fired_generated": len(kgen & sim_keys), "keys_fired_all": len(kall & sim_keys),
                       "rows": {k: {"total": len(v),
                                    "simulator_testable": sum(1 for i in v
                                                              if not coverage.hardware_transition(tr[i], spec["states"]))}
                                for k, v in sets.items()}}
        if not args.json:
            print(f"stories matched to the generated tests: {matched}; {len(spec['stories'])} stories replayed, "
                  f"{len(tr)} rows, {len(sim_keys) + len(hw_keys)} keys")
            print(f"by key: the generated tests fire {len(kgen & sim_keys)} of the {len(sim_keys)} simulator-testable keys "
                  f"({100 * len(kgen & sim_keys) / len(sim_keys):.1f} %); all stories fire {len(kall & sim_keys)} "
                  f"({100 * len(kall & sim_keys) / len(sim_keys):.1f} %)")
            print(f"by row:{'':<60} {'rows':>4} {'sim':>4} {'hw':>4}")
            for label, k in (("all rows", "all_rows"), ("fired by the generated tests", "fired_generated"),
                             ("fired by any story", "fired_all"),
                             ("never fired, key never fired (what coverage.py --list prints)", "never_fired_key_unexercised"),
                             ("never fired, a row with the same key fired", "never_fired_key_exercised")):
                v = sets[k]
                n_sim = sum(1 for i in v if not coverage.hardware_transition(tr[i], spec["states"]))
                print(f"{label:<66} {len(v):>4} {n_sim:>4} {len(v) - n_sim:>4}")
            print("\nrows never fired by any story although a row with the same key fired:")
            for i in hidden:
                t = tr[i]
                print(f"  {i:>4} {t['file']:<13} {t['from']:<34} {str(t.get('do')):<6} {str(t.get('arg'))[:25]:<26} "
                      f"when {str(t.get('when'))[:70]} -> {t.get('to') or t.get('push')}")
        if args.json:
            print(json.dumps(out, indent=2))
            return 0


    chosen: tuple[str, dict] | None = None
    if args.story:
        hit = [(s, st) for s, n, st in have if n == args.story]
        if not hit:
            print(f"no test named {args.story!r} in {', '.join(str(p.relative_to(ROOT)) for p in SUITES)}",
                  file=sys.stderr)
            return 2
        chosen = (hit[0][0], measure(spec, by_json, hit[0][1]))
    elif args.pick:
        ok = [(s, st) for s, n, st in have if not replay_story(spec, st)[1]]
        best = max(ok, key=lambda x: (len(x[1]["steps"]), x[1]["id"])) if ok else None
        if best is None:
            print("no test replays without error", file=sys.stderr)
            return 2
        chosen = (best[0], measure(spec, by_json, best[1]))

    if chosen is not None:
        suite, m = chosen
        m["suite"] = Path(suite).name
        out["detail"] = m
        if args.json:
            print(json.dumps(out, indent=2))
            return 0
        print(f"test {m['id']} of {suite} (story file {m['file']}): {m['steps']} steps, "
              f"{m['fired_occurrences']} transition occurrences, {m['transitions_distinct']} distinct transitions "
              f"({m['keys_distinct']} keys), {m['simulator_testable']} simulator-testable, {m['hardware']} hardware, "
              f"{m['states']} states, {m['unmatched']} unmatched; replay errors: {m['replay_errors'] or 'none'}")
        print(f"{'idx':>4} {'file':<13} {'x':>2} {'cls':<4} {'from':<34} {'do':<6} {'arg':<26} {'when':<26} -> to | push")
        for f in m["fired"]:
            t = tr[f["index"]]
            hw = coverage.hardware_transition(t, spec["states"])
            print(f"{f['index']:>4} {t['file']:<13} {f['times']:>2} {'hw' if hw else 'sim':<4} {t['from']:<34} "
                  f"{str(t.get('do')):<6} {str(t.get('arg'))[:25]:<26} {str(t.get('when'))[:25]:<26} "
                  f"-> {t.get('to') or t.get('push')}")
    elif args.json:
        print(json.dumps(out, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
