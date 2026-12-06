#!/usr/bin/env python3
"""Summaries for the specte-research out/cd measurement.

Reads run.json, output.xml and traces/ of every finished robot-* dir; prints compact tables.
usage: analyze.py generated|nightly [section ...]   (sections: runs tests kws fails diff trace boot)
"""

import json
import re
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path
from xml.etree import ElementTree as ET

OUT = Path("/tmp/opencode/specte-research/out/cd")
EXECS = {"spec": "spec", "rust": "rust_sim", "legacy": "legacy_sim"}
TARGET = {v: k for k, v in EXECS.items()}


def pct(vals, p):
    vals = sorted(vals)
    if not vals:
        return float("nan")
    k = (len(vals) - 1) * p
    f = int(k)
    c = min(f + 1, len(vals) - 1)
    return vals[f] + (vals[c] - vals[f]) * (k - f)


def load_run(d: Path):
    rec = json.loads((d / "run.json").read_text())
    root = ET.parse(d / "output.xml").getroot()
    tests = {}
    for suite in root.iter("suite"):
        src = Path(suite.attrib.get("source", "")).stem
        for t in suite.findall("test"):
            kws = []
            for kw in t.findall("kw"):
                collect(kw, kw.attrib.get("type", "KW"), 0, kws)
            st = t.find("status")
            msgs = [m.text.strip() for m in t.iter("msg") if m.attrib.get("level") in ("ERROR", "FAIL", "WARN")]
            tests[f"{src}/{t.attrib['name']}"] = {
                "status": st.attrib["status"], "elapsed": float(st.attrib["elapsed"]), "kws": kws, "msgs": msgs}
    return rec, tests


def collect(kw, type_, depth, out):
    """Flat list of (name, type, elapsed, status); nested keywords get type NESTED."""
    st = kw.find("status")
    out.append((kw.attrib["name"], type_ if depth == 0 else "NESTED", float(st.attrib["elapsed"]),
                st.attrib["status"]))
    for sub in kw.findall("kw"):
        collect(sub, type_, depth + 1, out)


def kw_time(t, name):
    return sum(k[2] for k in t["kws"] if k[0] == name)


def split(t):
    setup = sum(k[2] for k in t["kws"] if k[1] == "SETUP")
    teardown = sum(k[2] for k in t["kws"] if k[1] == "TEARDOWN")
    return setup, teardown, t["elapsed"] - setup - teardown


def load_traces(suite):
    """(exec, run) -> {test display name: steps}."""
    traces = defaultdict(dict)
    for d in sorted(OUT.glob("robot-*")):
        if not (d / "run.json").exists():
            continue
        rec = json.loads((d / "run.json").read_text())
        if rec["suite"] != suite:
            continue
        for f in (d / "traces" / rec["target"]).glob("*.json"):
            # output.xml keeps the test name as written in the suite, which is also the trace file stem
            traces[(TARGET[rec["target"]], rec["n"])][f.stem] = json.loads(f.read_text())["steps"]
    return traces


def short(v, n=70):
    return repr(str(v)[:n])


def step_desc(s):
    if s.get("step") == "action":
        extra = " ".join(f"{k}={short(v, 50)}" for k, v in s.items() if k not in ("step", "kind"))
        return ("action " + str(s.get("kind")) + " " + extra).strip()
    b = ",".join(str(x)[:16] for x in (s.get("buttons") or []))
    return f"screen {s.get('screen')} title={short(s.get('title'), 36)} note={short(s.get('note'), 26)} buttons=[{b[:60]}]"


def first_diff(a, b):
    for i, (x, y) in enumerate(zip(a, b)):
        if x != y:
            keys = sorted(k for k in set(x) | set(y) if x.get(k) != y.get(k))
            detail = "; ".join(f"{k}: {short(x.get(k))} vs {short(y.get(k))}" for k in keys)
            return keys, f"step {i} [{step_desc(x)[:140]}] :: {detail[:300]}"
    i = min(len(a), len(b))
    longer = a if len(a) > len(b) else b
    return ["length"], f"step {i}: one trace ends here ({len(a)} vs {len(b)} steps); extra: [{step_desc(longer[i])[:140]}]"


def fit(xs, ys):
    n = len(xs)
    mx, my = statistics.mean(xs), statistics.mean(ys)
    sxx = sum((x - mx) ** 2 for x in xs)
    sxy = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    b = sxy / sxx if sxx else 0.0
    return my - b * mx, b


def main():
    suite = sys.argv[1]
    sections = sys.argv[2:] or ["runs", "tests", "kws", "fails", "diff", "trace", "boot"]
    runs = defaultdict(list)  # exec -> [(n, rec, tests)]
    for d in sorted(OUT.glob("robot-*")):
        if not ((d / "run.json").exists() and (d / "output.xml").exists()):
            continue
        rec, tests = load_run(d)
        if rec["suite"] == suite:
            runs[TARGET[rec["target"]]].append((rec["n"], rec, tests))
    for ex in runs:
        runs[ex].sort(key=lambda r: r[0])
    execs = [e for e in ("spec", "rust", "legacy") if e in runs]
    names = set.intersection(*({n for n in runs[ex][0][2]} for ex in execs)) if execs else set()

    if "runs" in sections:
        print(f"== {suite}: runs")
        for ex in execs:
            for n, rec, tests in runs[ex]:
                c = Counter(t["status"] for t in tests.values())
                print(f"  {ex:6} run{n}: {rec['seconds']:7.2f} s rc={rec['rc']} passed={c['PASS']} failed={c['FAIL']}"
                      f" skipped={c['SKIP']} sum(test elapsed)={sum(t['elapsed'] for t in tests.values()):.2f}"
                      f" load1={rec['load_before'][0]} | {rec['summary']}")

    if "tests" in sections:
        print(f"== {suite}: per-test duration (s), pooled over runs")
        for ex in execs:
            vals = [t["elapsed"] for _, _, tests in runs[ex] for t in tests.values()]
            print(f"  {ex:6}: tests/run={len(runs[ex][0][2])} samples={len(vals)} min={min(vals):.2f} "
                  f"median={pct(vals, .5):.2f} mean={statistics.mean(vals):.2f} p90={pct(vals, .9):.2f} "
                  f"max={max(vals):.2f} total(sum)={sum(vals):.2f}")
        for ex in execs:
            per = defaultdict(list)
            for _, _, tests in runs[ex]:
                for name, t in tests.items():
                    per[name].append(t["elapsed"])
            slow = sorted(per.items(), key=lambda kv: (-statistics.median(kv[1]), kv[0]))[:5]
            print(f"  slowest {ex}: " + " | ".join(f"{n} {statistics.median(v):.2f}s" for n, v in slow))

    if "kws" in sections:
        print(f"== {suite}: where the time goes (pooled over runs)")
        for ex in execs:
            agg = defaultdict(list)
            setup = teardown = body = total = 0.0
            for _, _, tests in runs[ex]:
                for t in tests.values():
                    s, td, b = split(t)
                    setup, teardown, body = setup + s, teardown + td, body + b
                    total += t["elapsed"]
                    for k in t["kws"]:
                        if k[1] == "KW":
                            agg[k[0]].append(k[2])
            print(f"  {ex:6}: total={total:.2f}s setup(boot)={setup:.2f}s ({100 * setup / total:.0f}%) "
                  f"body={body:.2f}s ({100 * body / total:.0f}%) teardown={teardown:.2f}s ({100 * teardown / total:.0f}%)")
            top = sorted(agg.items(), key=lambda kv: -sum(kv[1]))[:6]
            print("         top body keywords: " + " | ".join(
                f"{n} n={len(v)} sum={sum(v):.1f} med={pct(v, .5):.3f} p90={pct(v, .9):.3f} max={max(v):.2f}"
                for n, v in top))
            slow = [k for _, _, tests in runs[ex] for t in tests.values() for k in t["kws"] if k[1] == "KW" and k[2] >= 2.9]
            allk = [k for _, _, tests in runs[ex] for t in tests.values() for k in t["kws"] if k[1] == "KW"]
            print(f"         body keywords >=2.9s (QUIET wait hit): {len(slow)}/{len(allk)} calls"
                  f" = {100 * sum(k[2] for k in slow) / max(sum(k[2] for k in allk), 1e-9):.1f}% of body time"
                  + (f"; by name {dict(Counter(k[0] for k in slow))}; in tests "
                     f"{dict(Counter(n.split('/')[1] for _, _, tests in runs[ex] for n, t in tests.items() for k in t['kws'] if k[1] == 'KW' and k[2] >= 2.9))}"
                     if slow else ""))

    if "fails" in sections:
        print(f"== {suite}: failing tests")
        any_fail = False
        for ex in execs:
            first = {}
            for n, _, tests in runs[ex]:
                for name, t in tests.items():
                    if t["status"] != "PASS":
                        first.setdefault(name, []).append((n, t["status"], t["msgs"][0] if t["msgs"] else ""))
            for name, fl in sorted(first.items()):
                any_fail = True
                print(f"  {ex:6} {name}: {fl[0][1]} in runs {[f[0] for f in fl]} -- "
                      f"{re.sub(chr(10), ' / ', fl[0][2])[:200]}")
            allstat = defaultdict(set)
            for n, _, tests in runs[ex]:
                for name, t in tests.items():
                    allstat[name].add(t["status"])
            flaky = sorted(n for n, s in allstat.items() if len(s) > 1)
            print(f"  {ex:6} flaky tests (status varies between runs): {len(flaky)}" + (f" {flaky}" if flaky else ""))
        if not any_fail:
            print("  (no failures)")

    if "diff" in sections and len(execs) > 1:
        print(f"== {suite}: status differential over the {len(names)} tests common to {execs} (all runs)")
        diff = []
        for name in sorted(names):
            by = {ex: sorted({tests[name]["status"] for _, _, tests in runs[ex]}) for ex in execs}
            if len({tuple(v) for v in by.values()}) > 1:
                diff.append((name, by))
        print(f"  tests with different status across executors: {len(diff)}")
        for name, by in diff[:15]:
            print(f"    {name}: " + ", ".join(f"{ex}={'+'.join(v)}" for ex, v in by.items()))

    if "trace" in sections and len(execs) > 1:
        tr = load_traces(suite)
        print(f"== {suite}: normalized story traces (robot-*/traces/<target>/<test>.json, with_layout=False)")
        print("  traces saved per (executor, run): " + ", ".join(
            f"{e}: " + ",".join(str(len(tr[(e, n)])) for n, _, _ in runs[e]) for e in execs))
        for ex in execs:
            ns = [n for n, _, _ in runs[ex] if (ex, n) in tr]
            common = set.intersection(*(set(tr[(ex, n)]) for n in ns))
            stable = sum(1 for name in common if all(tr[(ex, n)][name] == tr[(ex, ns[0])][name] for n in ns))
            print(f"  {ex:6} tests whose trace is identical across its own runs: {stable}/{len(common)}")
        for i, a in enumerate(execs):
            for b in execs[i + 1:]:
                same = skipped = 0
                diffs = []
                for name in sorted(names):
                    key = name.split("/", 1)[1]
                    ta, tb = tr[(a, 1)].get(key), tr[(b, 1)].get(key)
                    if ta is None or tb is None:
                        continue
                    if runs[a][0][2][name]["status"] != "PASS" or runs[b][0][2][name]["status"] != "PASS":
                        skipped += 1
                        continue
                    if ta == tb:
                        same += 1
                    else:
                        diffs.append((name, *first_diff(ta, tb)))
                steps = sum(len(tr[(a, 1)][n.split("/", 1)[1]]) for n in names if n.split("/", 1)[1] in tr[(a, 1)])
                print(f"  {a} vs {b}: identical={same} differ={len(diffs)} not compared (test failing)={skipped}"
                      f" [steps compared (a side)={steps}]")
                if diffs:
                    fields = Counter(k for d in diffs for k in d[1])
                    kinds = Counter("length" if d[1] == ["length"] else
                                    tr[(a, 1)][d[0].split("/", 1)[1]][int(d[2].split()[1])].get("step", "?")
                                    for d in diffs)
                    print(f"     first-diff field(s): {dict(fields.most_common(6))}; first-diff step kind: {dict(kinds)}")
                    for name, keys, desc in diffs[:5]:
                        ka, kb = name.split("/", 1)[1], name.split("/", 1)[1]
                        print(f"     e.g. {name} ({len(tr[(a, 1)][ka])} vs {len(tr[(b, 1)][kb])} steps): {desc[:330]}")
            if len(runs[a]) > 1:
                unstable = []
                for name in sorted(names):
                    key = name.split("/", 1)[1]
                    seqs = [tr[(a, n)].get(key) for n, _, _ in runs[a]]
                    if any(x is None for x in seqs) or any(x != seqs[0] for x in seqs):
                        first = next((n for n, x in zip([r[0] for r in runs[a]], seqs) if x != seqs[0]), None)
                        unstable.append((name, first, first_diff(seqs[0], tr[(a, first)][key])[1] if first else ""))
                print(f"  {a:6} tests whose trace varies between its own {len(runs[a])} runs: {len(unstable)}")
                for name, first, desc in unstable[:8]:
                    print(f"     e.g. {name}: run1 vs run{first}: {desc[:300]}")

    if "boot" in sections:
        print(f"== {suite}: boot vs steps, per test (Start Device = boot to first screen; Stop Device; body)")
        for ex in execs:
            boots, stops, saves, bodies, nk, durs = [], [], [], [], [], []
            for _, _, tests in runs[ex]:
                for t in tests.values():
                    boots.append(kw_time(t, "Start Device"))
                    stops.append(kw_time(t, "Stop Device"))
                    saves.append(kw_time(t, "Save Story Trace"))
                    bodies.append(split(t)[2])
                    nk.append(sum(1 for k in t["kws"] if k[1] == "KW"))
                    durs.append(t["elapsed"])
            tot = sum(boots) + sum(stops) + sum(saves) + sum(bodies)
            a, b = fit(nk, durs)
            print(f"  {ex:6}: Start Device med={pct(boots, .5):.2f} p90={pct(boots, .9):.2f} max={max(boots):.2f}"
                  f" [sum {100 * sum(boots) / tot:.0f}%] | Stop Device med={pct(stops, .5):.2f}"
                  f" [sum {100 * sum(stops) / tot:.0f}%] | Save Story Trace sum {sum(saves):.2f}s"
                  f" | body med={pct(bodies, .5):.2f} p90={pct(bodies, .9):.2f} max={max(bodies):.2f}"
                  f" [sum {100 * sum(bodies) / tot:.0f}%]")
            print(f"         test duration min={min(durs):.2f} median={pct(durs, .5):.2f} max={max(durs):.2f}"
                  f" stdev={statistics.pstdev(durs):.2f}; body keywords/test min={min(nk)} med={pct(nk, .5):.0f}"
                  f" max={max(nk)}; least-squares duration ~ {a:.2f}s + {b:.3f}s x (body keywords)")


if __name__ == "__main__":
    main()
