#!/usr/bin/env python3
"""Guard code generation for the Rust model, with a three-way differential test.

  .venv/bin/python tools/specgen/codegen.py            # writes two generated files, then says
  (cd rust/model && cargo test --offline --test guards_codegen)   # how to run the test

What it does:

1. Corpus. Every lookup the Python interpreter makes while the 323 stories replay is recorded:
   the variables at that moment, the flags of the action, and (by the Python evaluator,
   `eval_expr`, over the source guards) which guards are true. Unique valuations only.
   -> build/specgen/guard_corpus.jsonl
2. Code. Every compiled guard of rust/model/spec.json becomes one Rust function over
   `BTreeMap<String, Var>` and the flags, with the comparison and truth rules of the Rust
   interpreter copied into six small functions; plus a static index (state, action) -> candidate
   rows in table order.
   -> build/specgen/generated_guards.rs
3. The test rust/model/tests/guards_codegen.rs compares, over the corpus, three evaluations of
   every guarded row: Python (from the corpus), the Rust interpreter (`specte_model::eval`, a
   walk over the JSON tree) and the compiled function; it checks the index against a linear
   scan, and times both Rust forms.
"""
from __future__ import annotations

import collections
import copy
import json
import random
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import explore  # noqa: E402
import identity  # noqa: E402
from common import ROOT  # noqa: E402

sys.path.insert(0, str(ROOT / "python"))
from specter_harness.spec import SpecError, eval_expr, load_spec  # noqa: E402

OUT = ROOT / "build" / "specgen"
OPS = {"==": "eq", "!=": "ne", ">": "gt", "<": "lt", ">=": "ge", "<=": "le"}


def base_flags(m, action: dict) -> dict:
    """The flags of a lookup the interpreter did not answer (it returns them only on success)."""
    flags = dict(action.get("flags", {}))
    if m.in_host_request:
        flags["host request"] = True
    if action.get("do") in ("text", "digits", "mnemonic"):
        flags["$text"] = action.get("value", "")
    return flags


class Capture(identity.Recording):
    queries: list = []

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.fired: list = []

    def _find_transition(self, action):
        t = super()._find_transition(action)
        flags = dict(t["_flags"]) if t is not None else base_flags(self, action)
        if action.get("do") == "pin":
            flags["$pin"] = action.get("value")
        self.queries.append((self.state, action, flags, copy.deepcopy(self.vars)))
        return t


def jsonable(v):
    try:
        json.dumps(v)
        return v
    except TypeError:
        return str(v)


def corpus(spec: dict) -> dict:
    """Valuations seen at lookups, with the Python truth of every guarded row."""
    names = {a[1] for a in explore.guard_atoms(spec) if a[0] == "var"}
    for a in explore.guard_atoms(spec):
        if a[0] in explore.CMPS:
            for side in (a[1], a[2]):
                if isinstance(side, list) and side[0] == "var":
                    names.add(side[1])
    guarded = [i for i, t in enumerate(spec["transitions"]) if t.get("when")]
    Capture.queries = []
    for s in spec["stories"]:
        setup = s.get("setup", {})
        m = Capture(spec, start=setup.get("state", "boot"), variables=dict(setup.get("vars", {}), test_mnemonic=True))
        for st in s["steps"]:
            if "action" not in st:
                continue   # the first step of a committed story only states the starting screen
            try:
                explore._apply(spec, m, st)
            except SpecError:
                break
    records: dict = {}
    for state, action, flags, variables in Capture.queries:
        shadow = dict(variables)
        if action.get("do") == "pin":
            shadow["pin"] = action.get("value")
        v = {n: jsonable(shadow.get(n)) for n in sorted(names) if n in shadow}
        f = {k: jsonable(x) for k, x in flags.items()}
        key = json.dumps([v, f], sort_keys=True)
        if key in records:
            continue
        truth = [i for i in guarded
                 if eval_expr(spec["transitions"][i]["when"], shadow, flags)]
        records[key] = {"vars": v, "flags": f, "truth": truth}
    rows = list(records.values())
    with open(OUT / "guard_corpus.jsonl", "w") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    return {"lookups": len(Capture.queries), "valued": len(rows), "guarded_rows": len(guarded),
            "distinct_guards": len({json.dumps(spec["transitions"][i]["when"]) for i in guarded}),
            "variables": len(names)}


def fuzz(spec: dict, count: int = 3000, seed: int = 20261206) -> dict:
    """Random valuations of the guard variables, with the Python truth of every guarded row."""
    atoms = explore.guard_atoms(spec)
    domains: dict = collections.defaultdict(dict)   # name -> {json value: value} (ordered set)
    generic = [None, "", "x", "0", "1234", 0, 1, 2, 10, True, False]
    for a in atoms:
        if a[0] == "var":
            domains[a[1]].setdefault(json.dumps(None), None)
        elif a[0] in explore.CMPS:
            l, r = a[1], a[2]
            for var, other in ((l, r), (r, l)):
                if isinstance(var, list) and var[0] == "var" and isinstance(other, list) and other[0] == "lit":
                    domains[var[1]].setdefault(json.dumps(other[1]), other[1])
    for name in list(domains):
        for g in generic:
            domains[name].setdefault(json.dumps(g), g)
    guarded = [i for i, t in enumerate(spec["transitions"]) if t.get("when")]
    rng = random.Random(seed)
    errors = 0
    with open(OUT / "guard_fuzz.jsonl", "w") as fh:
        for _ in range(count):
            v = {n: list(d.values())[rng.randrange(len(d))] for n, d in domains.items()}
            truth = []
            for i in guarded:
                try:
                    if eval_expr(spec["transitions"][i]["when"], v, {}):
                        truth.append(i)
                except Exception:
                    errors += 1
            fh.write(json.dumps({"vars": v, "flags": {}, "truth": truth}) + "\n")
    return {"valued": count, "variables": len(domains), "python_errors": errors}


# ------------------------------------------------------------------ code generation
def expr(node, ind: str) -> str:
    """The compiled guard tree as a Rust expression (the leaves read through the copied rules)."""
    if node is True:
        return "true"
    kind = node[0]
    if kind == "and":
        return "(" + " && ".join(expr(n, ind) for n in node[1:]) + ")"
    if kind == "or":
        return "(" + " || ".join(expr(n, ind) for n in node[1:]) + ")"
    if kind == "not":
        return "!" + expr(node[1], ind)
    if kind in OPS:
        return f"{OPS[kind]}(&{value(node[1], ind)}, &{value(node[2], ind)})"
    return f"truthy(&{value(node, ind)})"


def value(node, ind: str) -> str:
    if node is True:
        return "Val::Bool(true)"
    kind = node[0]
    if kind == "var":
        return f'var_or_flag(vars, flags, {json.dumps(node[1])})'
    if kind == "flag":
        return f'flag(flags, {json.dumps(node[1])})'
    if kind == "lit":
        v = node[1]
        if isinstance(v, bool):
            return f"Val::Bool({str(v).lower()})"
        if isinstance(v, int):
            return f"Val::Int({v})"
        return f"Val::Str({json.dumps(v)}.to_string())"
    raise SystemExit(f"unknown node {node!r}")


HEAD = '''// Generated by tools/specgen/codegen.py from rust/model/spec.json. Do not edit.
#![allow(dead_code, unused_variables, non_snake_case, clippy::all, unused_parentheses)]
//! The guards of the flow tables as native functions. The value rules are a copy of the Rust
//! interpreter's private ones (`Val::cmp`, `Val::truthy`, `value_of` in rust/model/src/lib.rs);
//! the test guards_codegen.rs proves the copy equal over the corpus of every lookup the stories make.
use specte_model::{Val, Var};
use std::collections::BTreeMap;

pub type Vars = BTreeMap<String, Var>;
pub type Flags = BTreeMap<String, Val>;
pub type GuardFn = fn(&Vars, &Flags) -> bool;

#[inline]
pub fn var_or_flag(vars: &Vars, flags: &Flags, name: &str) -> Val {
    if let Some(v) = flags.get(name) {
        return v.clone();
    }
    if name == "pin" {
        if let Some(v) = flags.get("$pin") {
            return v.clone();
        }
    }
    match vars.get(name) {
        Some(Var::Bool(b)) => Val::Bool(*b),
        Some(Var::Int(i)) => Val::Int(*i),
        Some(Var::Str(s)) => Val::Str(s.clone()),
        _ => Val::Null,
    }
}

#[inline]
pub fn flag(flags: &Flags, name: &str) -> Val {
    flags.get(name).cloned().unwrap_or(Val::Bool(false))
}

#[inline]
pub fn truthy(v: &Val) -> bool {
    !matches!(v, Val::Null | Val::Bool(false) | Val::Int(0)) && as_str(v) != ""
}

#[inline]
pub fn as_str(v: &Val) -> String {
    match v {
        Val::Str(s) => s.clone(),
        Val::Int(i) => i.to_string(),
        Val::Bool(b) => b.to_string(),
        Val::Null => String::new(),
    }
}

// the rules of Val::cmp: Int with Int compares, Str and Bool only for equality, two nulls are
// equal, and two values of different kinds are never equal
#[inline] pub fn eq(a: &Val, b: &Val) -> bool { a == b }
#[inline] pub fn ne(a: &Val, b: &Val) -> bool { a != b }
#[inline] pub fn gt(a: &Val, b: &Val) -> bool { matches!((a, b), (Val::Int(x), Val::Int(y)) if x > y) }
#[inline] pub fn lt(a: &Val, b: &Val) -> bool { matches!((a, b), (Val::Int(x), Val::Int(y)) if x < y) }
#[inline] pub fn ge(a: &Val, b: &Val) -> bool { matches!((a, b), (Val::Int(x), Val::Int(y)) if x >= y) }
#[inline] pub fn le(a: &Val, b: &Val) -> bool { matches!((a, b), (Val::Int(x), Val::Int(y)) if x <= y) }
'''

TAIL = """
/// Candidate rows of a lookup, in table order: the interpreter scans all @N@ rows, this is a
/// binary search over @M@ (state, action) pairs.
pub static INDEX: [(&str, &str, &[usize]); @M@] = [
@INDEX@
];

pub fn candidates(from: &str, do_: &str) -> &'static [usize] {
    INDEX.binary_search_by(|p| (p.0, p.1).cmp(&(from, do_))).map(|i| INDEX[i].2).unwrap_or(&[])
}
"""


def generate(cspec: dict) -> dict:
    lines = [HEAD]
    guards = []
    n_fn = 0
    by_expr: dict = {}
    for i, t in enumerate(cspec["transitions"]):
        when = t.get("when")
        if when is None:
            guards.append("None")
            continue
        key = json.dumps(when)
        if key not in by_expr:
            name = f"guard_{n_fn}"
            n_fn += 1
            by_expr[key] = name
            lines.append(f"fn {name}(vars: &Vars, flags: &Flags) -> bool {{ {expr(when, '')} }}\n")
        guards.append(f"Some({by_expr[key]})")
    lines.append(f"pub static GUARDS: [Option<GuardFn>; {len(guards)}] = [\n    " + ",\n    ".join(guards) + ",\n];\n")
    groups: dict = collections.OrderedDict()
    for i, t in enumerate(cspec["transitions"]):
        groups.setdefault((t["from"], t.get("do")), []).append(i)
    rows = ",\n".join(f"    ({json.dumps(k[0])}, {json.dumps(k[1])}, &{v!r})" for k, v in sorted(groups.items()))
    tail = TAIL.replace("@N@", str(len(cspec["transitions"]))).replace("@M@", str(len(groups))).replace("@INDEX@", rows)
    lines.append(tail)
    (OUT / "generated_guards.rs").write_text("\n".join(lines))
    real = sum(1 for t in cspec["transitions"] if t.get("when") not in (None, True))
    return {"rows": len(cspec["transitions"]), "guards": real, "functions": n_fn,
            "lines": sum(l.count("\n") for l in lines) + len(lines), "pairs": len(groups),
            "largest_group": max(len(v) for v in groups.values())}


def main() -> int:
    t0 = time.time()
    OUT.mkdir(parents=True, exist_ok=True)
    spec = load_spec()
    cspec = json.loads((ROOT / "rust/model/spec.json").read_text())
    c = corpus(spec)
    f = fuzz(spec)
    g = generate(cspec)
    print(f"corpus: {c['lookups']} lookups in the {len(spec['stories'])} stories, {c['valued']} distinct valuations, "
          f"{c['guarded_rows']} guarded rows ({c['distinct_guards']} distinct guards) over {c['variables']} variables")
    print(f"random valuations: {f['valued']} over {f['variables']} variables, {f['python_errors']} the Python evaluator refuses")
    print(f"generated: {g['guards']} guarded rows as {g['functions']} functions, {g['lines']} lines; "
          f"index of {g['pairs']} (state, action) pairs, largest group {g['largest_group']} rows")
    print(f"{time.time() - t0:.1f} s; files in {OUT.relative_to(ROOT)}")
    print("test: (cd rust/model && cargo test --offline --test guards_codegen -- --nocapture)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
