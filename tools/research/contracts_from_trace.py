#!/usr/bin/env python3
"""Function-level contracts from the legacy firmware's traced calls (EXP-A, step 4).

`emit` reads a trace written by tools/research/trace_firmware.py and turns the calls of the
functions a counterparts file names into a vector document of the rewrite harness
(tools/rewrite-harness/rewrite/vectors.py): one vector per distinct argument tuple, the
result the legacy firmware returned, and the story that made the call (ticks to wall time
through the tracer's marks and heartbeats, wall time to the Robot test).
`extra` records generated inputs of the same shape from the legacy module in CPython,
through the harness's own shim, twice as the harness does: a trace holds only what the
stories pass (valid mnemonics), so the boundary values have to be made and answered by the
legacy module itself.
`replay` builds the harness's dispatcher (`dispatcher_source`, `_judge`) around the Rust
counterparts and judges every comparable vector.

The contract file holds the arguments as traced (a mnemonic stays in it): write it outside
the repository. `--summary` is the file to commit: counts and samples that carry no value.
"""

from __future__ import annotations

import argparse
import bisect
import collections
import hashlib
import json
import re
import shutil
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import trace_firmware as tf  # noqa: E402

HARNESS = HERE.parent / "rewrite-harness"
SECRET = re.compile(r"\b(xprv|xpub|tprv|tpub|zpub|vpub|upub|ypub)[A-Za-z0-9]{20,}|BEGIN PRIVATE|ghp_|sk-|AKIA")
WORDS = re.compile(r"^(?:[a-z]{3,8} ){1,}[a-z]{3,8}$")  # two or more lowercase words


def harness():
    sys.path.insert(0, str(HARNESS))
    from rewrite import vectors as V  # noqa: E402
    from rewrite.config import Config  # noqa: E402
    from rewrite.contracts_py import PyFunction  # noqa: E402
    from rewrite.rustcrate import cargo, cargo_env, write_crate  # noqa: E402
    return V, Config, PyFunction, cargo, cargo_env, write_crate


# --------------------------------------------------------------------------- #
# Values: the tracer's encoding to the harness's (`enc` of vectors.py)
# --------------------------------------------------------------------------- #

def enc_float(v):
    if v != v:
        return {"t": "float", "v": "nan"}
    if v == float("inf"):
        return {"t": "float", "v": "inf"}
    if v == float("-inf"):
        return {"t": "float", "v": "-inf"}
    return {"t": "float", "v": v}


def convert(v):
    """A traced value as the harness encodes it, or None when a contract cannot carry it
    (a placeholder, a truncated text or byte string, a longer list, a dict)."""
    if v is None:
        return {"t": "null"}
    if isinstance(v, bool):
        return {"t": "bool", "v": v}
    if isinstance(v, int):
        return {"t": "int", "v": v} if -(2 ** 63) <= v <= 2 ** 64 - 1 else {"t": "bigint", "v": str(v)}
    if isinstance(v, float):
        return enc_float(v)
    if isinstance(v, str):
        if v.startswith("hex:"):
            body = v[4:]
            return {"t": "bytes", "hex": body} if re.fullmatch(r"[0-9a-f]*", body) else None
        if len(v) > 160 or tf.PLACEHOLDER.match(v):
            return None
        return {"t": "str", "v": v}
    if isinstance(v, list):
        if any(isinstance(x, str) and tf.PLACEHOLDER.match(x) for x in v):
            return None
        out = [convert(x) for x in v]
        return None if any(o is None for o in out) else {"t": "seq", "items": out}
    return None


def sample(v):
    """A value for a committed file: no mnemonic, key, hex or digit string."""
    if isinstance(v, str):
        if WORDS.match(v):
            return "<%d words, sha256 %s>" % (len(v.split(" ")), hashlib.sha256(v.encode()).hexdigest()[:8])
        if SECRET.search(v) or re.search(r"\b(bc|bcrt|tb)1[a-z0-9]{6,}", v) or "bcrt1" in v or "tb1" in v:
            return "<secret-like or address-like string>"
        m = tf.mask(v)
        return m if len(m) <= 48 else m[:45] + "..."
    if isinstance(v, list):
        return [sample(x) for x in v]
    if isinstance(v, dict):
        return {str(k): sample(x) for k, x in v.items()}
    return v


# --------------------------------------------------------------------------- #
# emit
# --------------------------------------------------------------------------- #

def read_trace(path: Path, labels: set[str]):
    calls = collections.defaultdict(list)
    anchors = []  # per simulator process: (ticks, wall ms) of the marks and the heartbeats
    records = 0
    with open(path, encoding="utf-8") as f:
        for line in f:
            try:
                rec = json.loads(line)
            except Exception:
                continue
            if "boot" in rec:
                anchors.append([])
                continue
            if "mark" in rec or "hb" in rec:
                if anchors and rec.get("w"):
                    anchors[-1].append((rec.get("t", rec.get("hb")), rec["w"]))
                continue
            if "f" not in rec:
                continue
            records += 1
            key = rec["m"] + "." + rec["f"]
            if key in labels:
                calls[key].append((len(anchors) - 1, rec))
    return calls, anchors, records, len(anchors)


def robot_tests(path: Path):
    """The tests of output.xml in execution order: the suite boots one simulator per test,
    so the n-th boot line of the trace is the n-th test."""
    return [t.get("name") for t in ET.parse(path).iter("test")]


def cmd_emit(a):
    counterparts = json.loads(Path(a.counterparts).read_text(encoding="utf-8"))
    entries = {k: v for k, v in counterparts["functions"].items() if v.get("trace")}
    calls, anchors, records, processes = read_trace(Path(a.trace), {e["trace"] for e in entries.values()})
    tests = robot_tests(Path(a.robot)) if a.robot else []
    doc = {"trace_records": records, "simulator_processes": processes, "robot_tests": len(tests),
           "source": "trace of tools/research/trace_firmware.py; the legacy firmware's own calls", "vectors": [], "functions": {}}
    for label, e in entries.items():
        recs = calls.get(e["trace"], [])
        st = collections.Counter()
        groups = collections.OrderedDict()
        for proc, rec in recs:
            st["calls"] += 1
            if rec.get("k"):
                st["with_kwargs"] += 1
                continue
            args = rec.get("a")
            if not isinstance(args, list) or len(args) != e["arity"]:
                st["other_arity"] += 1
                continue
            enc_args = [convert(x) for x in args]
            if any(x is None for x in enc_args):
                st["argument_not_carriable"] += 1
                continue
            if "x" in rec:
                res = ("raises", rec["x"])
            else:
                r = convert(rec.get("r"))
                if r is None:
                    st["result_not_carriable"] += 1
                    continue
                res = ("ok", json.dumps(r, sort_keys=True))
            key = json.dumps(enc_args, sort_keys=True)
            g = groups.setdefault(key, {"args": enc_args, "results": collections.Counter(), "tests": collections.Counter()})
            g["results"][res] += 1
            name = tests[proc] if 0 <= proc < len(tests) else "<no test for this process>"
            g["tests"][name] += 1
            st["carriable"] += 1
        rows = {}
        for key, g in groups.items():
            results = g["results"]
            status = "unstable" if len(results) > 1 else ("comparable" if next(iter(results))[0] == "ok" else "raises")
            kind, value = next(iter(results))
            legacy = {"error": value.split(": ", 1)[0], "message": value.split(": ", 1)[1] if ": " in value else ""} if kind == "raises" else {"result": json.loads(value)}
            rows[key] = {"fn": e["trace"].split(".")[-1], "args": g["args"], "legacy": legacy, "status": status,
                         "origin": {"source": "trace", "count": sum(g["tests"].values()), "tests": [list(t) for t in g["tests"].most_common()]}}
        doc["functions"][label] = {"entry": e, "stats": dict(st), "trace_vectors": rows}
        print("%-44s calls %5d  kwargs %3d  carriable %5d  distinct %4d  tests attributed %3d" % (
            label, st["calls"], st["with_kwargs"], st["carriable"], len(rows),
            sum(1 for r in rows.values() if not all(t[0].startswith("<no test") for t in r["origin"]["tests"]))), file=sys.stderr)
    doc["tests"] = tests
    doc["attribution_basis"] = ("the n-th boot line of the trace is the n-th test of output.xml in execution order "
                                "(%d processes, %d tests)" % (processes, len(tests)))
    Path(a.out).write_text(json.dumps(doc), encoding="utf-8")
    if a.summary:
        Path(a.summary).write_text(json.dumps(masked(doc), indent=1), encoding="utf-8")
    return 0


# --------------------------------------------------------------------------- #
# extra: generated inputs of the same shape, answered by the legacy module
# --------------------------------------------------------------------------- #

def mutations(mnemonic: str):
    w = mnemonic.split(" ")
    out = {"one_word": w[0], "eleven_words": " ".join(w[:11]), "thirteen_words": " ".join(w + [w[0]]),
           "fifteen_words": " ".join(w + w[:3]), "twenty_four_words": mnemonic + " " + mnemonic,
           "last_word_swapped": " ".join(w[:-1] + [w[1] if w[1] != w[-1] else w[0]]),
           "unknown_word": " ".join(w[:-1] + ["notaword"]), "upper_case": mnemonic.upper(),
           "double_spaces": "  ".join(w), "leading_space": " " + mnemonic, "trailing_space": mnemonic + " ",
           "words_sorted": " ".join(sorted(w))}
    return out


def cmd_extra(a):
    V, Config, PyFunction, cargo, cargo_env, write_crate = harness()
    doc = json.loads(Path(a.out).read_text(encoding="utf-8"))
    entry = doc["functions"][a.function]["entry"]
    seen = {json.dumps(v["args"], sort_keys=True) for v in doc["functions"][a.function]["trace_vectors"].values()}
    traced = [v["args"][0]["v"] for v in doc["functions"][a.function]["trace_vectors"].values() if v["args"][0]["t"] == "str"]
    wanted = collections.OrderedDict()
    if a.generator == "mnemonic":
        wanted[json.dumps([{"t": "str", "v": ""}])] = "empty"
        wanted[json.dumps([{"t": "str", "v": " ".join(["abandon"] * 12)}])] = "twelve_times_abandon"
        for m in traced:
            for name, text in mutations(m).items():
                k = json.dumps([{"t": "str", "v": text}])
                if k not in seen:
                    wanted.setdefault(k, name)
    calls = [{"id": i, "fn": entry["trace"].split(".")[-1], "args": json.loads(k), "kw": {}} for i, k in enumerate(wanted)]
    work = Path(a.work)
    work.mkdir(parents=True, exist_ok=True)
    V._write_shim(work)
    cfg = Config(root=Path(a.legacy_src), state_dir=work, source_python=[sys.executable],
                 source_pythonpath=[str(Path(a.legacy_src).resolve())])
    port = SimpleNamespace(module=SimpleNamespace(path=str(Path(a.legacy_src) / a.package / "__init__.py")), module_name=a.package_module)
    t0 = time.time()
    first, fatal = V._run_shim(cfg, port, calls, work)
    second, _ = V._run_shim(cfg, port, calls, work) if not fatal else ({}, None)
    stats, rows = collections.Counter(), {}
    keys = list(wanted)
    for c in calls:
        x, y = first.get(c["id"]), second.get(c["id"])
        if x is None or y is None or "status" in x or "status" in y:
            stats["no answer from the legacy module"] += 1
            continue
        if "error" in x and "error" in y:
            legacy, status = {"error": x["error"], "message": x.get("message", "")}, ("raises" if x["error"] == y["error"] else "unstable")
        elif "error" in x or "error" in y or x.get("result") != y.get("result"):
            legacy, status = {"error": (x.get("error") or y.get("error") or "unstable")}, "unstable"
        else:
            legacy, status = {"result": x["result"]}, "comparable"
        stats[status] += 1
        rows[keys[c["id"]]] = {"fn": c["fn"], "args": c["args"], "legacy": legacy, "status": status,
                               "origin": {"source": "generated", "mutation": wanted[keys[c["id"]]]}}
    doc["functions"][a.function]["extra_vectors"] = rows
    doc["functions"][a.function]["extra_stats"] = {"fatal": fatal, "seconds": round(time.time() - t0, 1), **stats}
    Path(a.out).write_text(json.dumps(doc), encoding="utf-8")
    if a.summary:
        Path(a.summary).write_text(json.dumps(masked(doc), indent=1), encoding="utf-8")
    print("extra: %d inputs, %s, fatal=%s, %.1f s" % (len(calls), dict(stats), fatal, time.time() - t0), file=sys.stderr)
    return 1 if fatal else 0


# --------------------------------------------------------------------------- #
# replay
# --------------------------------------------------------------------------- #

def cmd_replay(a):
    V, Config, PyFunction, cargo, cargo_env, write_crate = harness()
    doc = json.loads(Path(a.out).read_text(encoding="utf-8"))
    repo = HERE.parent.parent
    counterparts = json.loads(Path(a.counterparts).read_text(encoding="utf-8"))["functions"]
    crates = {e["crate"]: str((repo / e["crate_dir"]).resolve()) for e in counterparts.values() if e.get("crate")}
    driven = {label for label, e in counterparts.items() if e.get("crate")}
    adapters, pys = [], []
    for label, e in counterparts.items():
        if not e.get("crate") or label not in doc["functions"]:
            continue
        name = e["trace"].split(".")[-1]
        names = [p.split(":")[0].strip() for p in e["params"]]
        target = "::".join([e["crate"].replace("-", "_"), *e["path"], e["name"]])
        adapters.append("pub fn %s(%s) -> %s { %s(%s) }" % (name, ", ".join(e["params"]), e["ret"], target, ", ".join(names)))
        pys.append(PyFunction(name=name, params=names, lines=(0, 0)))
    port = SimpleNamespace(module=SimpleNamespace(functions=pys))
    code, notes = V.dispatcher_source(port, "\n".join(adapters))
    if not code:
        print("not driven: %s" % notes, file=sys.stderr)
        return 1
    work = Path(a.work)
    work.mkdir(parents=True, exist_ok=True)
    cfg = Config(root=repo, state_dir=work, rust_deps=["%s = { path = %s }" % (c, json.dumps(d)) for c, d in crates.items()],
                 rust_offline=not a.online, rust_timeout=a.timeout)
    crate = work / "crate"
    write_crate(crate, "\n".join(adapters) + "\n\n" + code, cfg, V.RWVEC_BIN)
    shutil.copyfile(repo / "rust" / "Cargo.lock", crate / "Cargo.lock")
    t0 = time.time()
    try:
        proc = cargo(["build", "-q", "--bin", "rwvec"], crate, cfg, a.timeout)
    except (OSError, subprocess.TimeoutExpired) as e:
        print("could not build the replay binary: %s" % e, file=sys.stderr)
        return 1
    doc["replay"] = {"build_seconds": round(time.time() - t0, 1), "build_returncode": proc.returncode,
                     "build_errors": [ln.strip()[:200] for ln in (proc.stdout + proc.stderr).splitlines() if "error" in ln][:5],
                     "dispatcher_notes": notes, "adapters": adapters}
    if proc.returncode != 0:
        Path(a.out).write_text(json.dumps(doc), encoding="utf-8")
        print("\n".join(doc["replay"]["build_errors"]), file=sys.stderr)
        return 1
    comparable = [(label, v) for label, f in doc["functions"].items() if label in driven
                  for kind in ("trace_vectors", "extra_vectors")
                  for v in f.get(kind, {}).values() if v["status"] in ("comparable", "raises")]
    calls = [{"id": i, "fn": v["fn"], "args": v["args"]} for i, (_, v) in enumerate(comparable)]
    calls_file = work / "calls.json"
    calls_file.write_text(json.dumps(calls), encoding="utf-8")
    binary = Path(cargo_env(cfg)["CARGO_TARGET_DIR"]) / "debug" / "rwvec"
    run = subprocess.run([str(binary), str(calls_file)], capture_output=True, text=True, timeout=120, cwd=str(crate))
    got = {}
    for line in run.stdout.splitlines():
        try:
            row = json.loads(line)
            got[int(row["id"])] = row
        except Exception:
            continue
    verdicts = []
    for i, (label, v) in enumerate(comparable):
        r = got.get(v_id := i)
        if r is None:
            kind, message = "mismatch", "no result; the port stopped or crashed before this call"
        else:
            kind, message = V._judge(v["legacy"], r)
        verdicts.append({"function": label, "source": v["origin"]["source"], "mutation": v["origin"].get("mutation"), "status": v["status"], "kind": kind, "message": message, "args": v["args"]})
    per = collections.Counter((x["function"], x["source"], x["kind"]) for x in verdicts)
    doc["replay"].update({"run_seconds": round(time.time() - t0, 1), "comparable": len(comparable),
                          "per_function_source_kind": [{"function": f, "source": s, "kind": k, "count": n} for (f, s, k), n in sorted(per.items())],
                          "mismatch_count": sum(1 for x in verdicts if x["kind"] == "mismatch"),
                          "mismatch_by_mutation": dict(collections.Counter(x.get("mutation") for x in verdicts if x["kind"] == "mismatch")),
                          "mismatches": [dict(x, args=[sample(json.loads(json.dumps(aa))) for aa in x["args"]]) for x in verdicts if x["kind"] == "mismatch"][:10],
                          "unsupported": [x for x in verdicts if x["kind"] == "unsupported"]})
    Path(a.out).write_text(json.dumps(doc), encoding="utf-8")
    if a.summary:
        Path(a.summary).write_text(json.dumps(masked(doc), indent=1), encoding="utf-8")
    print("replay: %d comparable, build %.1f s, total %.1f s; %s" % (len(comparable), doc["replay"]["build_seconds"], doc["replay"]["run_seconds"], dict(per)), file=sys.stderr)
    for m in doc["replay"]["mismatches"][:10]:
        print("  mismatch %s %s: %s" % (m["function"], m["args"], m["message"]), file=sys.stderr)
    return 0 if not doc["replay"]["mismatches"] else 2


# --------------------------------------------------------------------------- #

def masked(doc):
    """The committed form: every argument replaced by `sample`, the per-test list capped."""
    out = {k: doc[k] for k in ("trace_records", "simulator_processes", "robot_tests", "source") if k in doc}
    out["functions"] = {}
    for label, f in doc["functions"].items():
        g = {"entry": f["entry"], "stats": f["stats"]}
        for kind in ("trace_vectors", "extra_vectors"):
            rows = list(f.get(kind, {}).values())
            if not rows:
                continue
            results = collections.Counter(json.dumps(r["legacy"]) for r in rows)
            g[kind] = {"vectors": len(rows), "by_status": dict(collections.Counter(r["status"] for r in rows)),
                       "distinct_results": len(results), "results_top": results.most_common(6),
                       "tests": len({t[0] for r in rows for t in r["origin"].get("tests", []) if not t[0].startswith("<no test")}),
                       "calls_unattributed": sum(t[1] for r in rows for t in r["origin"].get("tests", []) if t[0].startswith("<no test")),
                       "samples": [{"args": [sample(x["v"]) if x["t"] == "str" else x for x in r["args"]], "legacy": r["legacy"]} for r in rows[:3]]}
            if kind == "extra_vectors":
                g[kind]["by_mutation_and_result"] = dict(collections.Counter("%s -> %s" % (r["origin"].get("mutation"), json.dumps(r["legacy"])) for r in rows))
        if "extra_stats" in f:
            g["extra_stats"] = f["extra_stats"]
        out["functions"][label] = g
    if "replay" in doc:
        out["replay"] = doc["replay"]
    text = json.dumps(out)
    text = re.sub(r"\b(?:[a-z]{3,8} ){5,}[a-z]{3,8}\b", "<words>", text)
    text = re.sub(r"\b(bc|bcrt|tb)1[a-z0-9]*(?: [a-z0-9]{2,8})*", "<address>", text)
    return json.loads(text)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="command", required=True)
    e = sub.add_parser("emit")
    e.add_argument("--trace", required=True)
    e.add_argument("--robot", help="output.xml of the traced run (test times)")
    e.add_argument("--counterparts", required=True)
    e.add_argument("--out", required=True, help="the contract file: outside the repository")
    e.add_argument("--summary", help="the masked form: the file to commit")
    x = sub.add_parser("extra")
    x.add_argument("--out", required=True)
    x.add_argument("--summary")
    x.add_argument("--function", required=True)
    x.add_argument("--generator", default="mnemonic")
    x.add_argument("--legacy-src", required=True, help="the legacy package's parent directory, read-only")
    x.add_argument("--package", default="embit")
    x.add_argument("--package-module", default="embit.bip39")
    x.add_argument("--work", required=True)
    r = sub.add_parser("replay")
    r.add_argument("--out", required=True)
    r.add_argument("--summary")
    r.add_argument("--counterparts", required=True)
    r.add_argument("--work", required=True)
    r.add_argument("--timeout", type=int, default=360)
    r.add_argument("--online", action="store_true", help="let cargo fetch")
    a = ap.parse_args()
    return {"emit": cmd_emit, "extra": cmd_extra, "replay": cmd_replay}[a.command](a)


if __name__ == "__main__":
    sys.exit(main())
