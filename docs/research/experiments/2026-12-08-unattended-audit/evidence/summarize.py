#!/usr/bin/env python3
"""Per-story verdict table over the soak's rounds. Scratch tool of the audit only."""
import json
import sys
import xml.etree.ElementTree as ET
from collections import defaultdict
from pathlib import Path

S = Path("/tmp/opencode/audit-soak")
LIMIT = int(sys.argv[1]) if len(sys.argv) > 1 else 4000


def tests(elem, prefix=()):
    for item in elem:
        if item.tag == "suite":
            yield from tests(item, prefix + (item.get("name", ""),))
        elif item.tag == "test":
            yield "/".join(prefix + (item.get("name", ""),)), item


def collect(limit=LIMIT):
    rows = []  # suite, exec, round, test, status, elapsed, msg
    for xml in sorted(S.glob("runs/*/*/*/output.xml")):
        if not xml.stat().st_size:
            continue
        try:
            root = ET.parse(xml).getroot()
        except ET.ParseError:
            continue
        suite, exec_, round_ = xml.parts[-4:-1]
        if int(round_) > limit:
            continue
        for name, test in tests(root):
            st = test.find("status")
            msg = test.find("msg")
            rows.append((suite, exec_, int(round_), name, (st.get("status") if st is not None else "?"),
                         float(st.get("elapsed", 0)) if st is not None else 0.0,
                         (msg.text or "")[:160] if msg is not None else ""))
    return rows


def main():
    limit = int(sys.argv[1]) if len(sys.argv) > 1 else 4000
    rows = collect(limit)
    print(f"{len(rows)} test results read (rounds up to {limit})")
    by = defaultdict(lambda: defaultdict(list))  # (suite, exec) -> test -> [(round, status, msg)]
    seen = set()
    for suite, exec_, rnd, name, status, secs, msg in rows:
        by[(suite, exec_)][name].append((rnd, status, secs, msg))
        seen.add((suite, exec_, rnd))
    runs = defaultdict(set)
    for suite, exec_, rnd in seen:
        runs[(suite, exec_)].add(rnd)
    print("\nruns per executor (complete rounds with output):")
    for key in sorted(runs):
        print(f"  {key[0]:9} {key[1]:20} {len(runs[key])}")
    print("\nstories whose verdict is not the same in every round:")
    unstable = 0
    for key in sorted(by):
        for name, runs_ in sorted(by[key].items()):
            statuses = {s for _, s, _, _ in runs_}
            if len(statuses) > 1 or (statuses and "?" in statuses) or (runs_ and statuses == {"FAIL"} and len(runs_) == 1):
                unstable += 1
                print(f"  {key[0]} {key[1]} {name}: " + ", ".join(f"r{r}={s}" for r, s, _, _ in runs_))
                for r, s, _, m in runs_:
                    if s != "PASS":
                        print(f"      r{r}: {m[:150]}")
                        break
    print(f"  ({unstable})")
    print("\nverdicts that differ between executors (per suite, latest round):")
    for suite in ("generated", "recorded"):
        latest = {name: (rnd, st) for name, rr in by[(suite, "spec")].items() for rnd, st, _, _ in [max(rr)]}
        for exec_ in ("rust_sim", "legacy_sim", "legacy_sim_frozen"):
            diff = []
            for name, rr in by[(suite, exec_)].items():
                rnd, st, _, _ = max(rr)
                base = latest.get(name)
                if base and base[1] != st:
                    diff.append((name, f"{base[1]}/{st}"))
            print(f"  {suite} spec vs {exec_}: {len(diff)} differ; " + "; ".join(f"{n} {d}" for n, d in diff[:40]))
    print("\nmedian seconds per story:")
    for key in sorted(by):
        secs = sorted(s for rr in by[key].values() for _, _, s, _ in rr)
        if secs:
            print(f"  {key[0]} {key[1]}: {secs[len(secs) // 2]:.1f} (n={len(secs)})")
    (S / "verdicts.json").write_text(json.dumps(
        [dict(suite=a, exec=b, round=c, test=d, status=e, secs=f, msg=g) for a, b, c, d, e, f, g in rows]))


main()
