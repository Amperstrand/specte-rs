"""Recorded calls: the differential oracle for a software port.

A vector is one call of the LEGACY Python module: the arguments the unit tests already use
(plus generated inputs of the same shape), with the result recorded from the legacy
implementation only, twice, so that nondeterministic calls are recognised and excluded.
The model never sees the recorded results. After the port compiles, a small dispatcher is
generated from the port's own signatures and the same calls are replayed against it.
"""

from __future__ import annotations

import ast
import itertools
import json
import os
import random
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

from .contracts_rs import RustFn, _norm, parse_rust
from .rustcrate import cargo, cargo_env, crate_dir, write_crate

# Arguments are evaluated with these names only; anything else is not a literal expression.
SAFE_NAMES = {"bytes": bytes, "bytearray": bytearray, "range": range, "list": list, "tuple": tuple,
              "int": int, "str": str, "bool": bool, "float": float, "set": set, "frozenset": frozenset,
              "dict": dict, "memoryview": memoryview}
INTS = [0, 1, 2, 3, 4, 5, 7, 8, 9, 12, 15, 16, 17, 24, 31, 32, 33, 48, 63, 64, 65, 100, 127, 128, 255,
        256, 257, 1000, 4096]
FLOATS = [0.0, 0.5, 1.0, -1.0, 2.5, 1e-9]
STRS = ["", "a", "abc", "hello world", "Hello, World!", "\n", "a-b_c.d", "ü"]
BYTES = [b"", b"\x00", b"\x00\x00", b"\x00\x00\x00", b"\x00\x00\x00\x00", b"\xff\xff\xff\xff",
         b"\x11" * 32, b"\x00" * 31 + b"\x2a", bytes(range(8)), bytes(range(32)), bytes(range(4, 8)),
         bytes([1, 1, 2, 2, 3, 3, 4, 4]), random.Random(1234).randbytes(32), random.Random(99).randbytes(7)]
MAX_EXTRA_PER_FN = 40
MAX_LOOP_EXPANSION = 64
SHIM_TIMEOUT = 180
RUN_TIMEOUT = 120

INT_TYPES = {"u8", "u16", "u32", "u64", "u128", "usize", "i8", "i16", "i32", "i64", "i128", "isize"}
STD_PREFIXES = ("std::", "core::", "alloc::")


# --------------------------------------------------------------------------- #
# Value encoding (identical in the shim and in the generated Rust dispatcher)
# --------------------------------------------------------------------------- #

def enc(v):
    if v is None:
        return {"t": "null"}
    if isinstance(v, bool):
        return {"t": "bool", "v": v}
    if isinstance(v, int):
        if -(2 ** 63) <= v <= 2 ** 64 - 1:
            return {"t": "int", "v": v}
        return {"t": "bigint", "v": str(v)}
    if isinstance(v, float):
        if v != v:
            return {"t": "float", "v": "nan"}
        if v == float("inf"):
            return {"t": "float", "v": "inf"}
        if v == float("-inf"):
            return {"t": "float", "v": "-inf"}
        return {"t": "float", "v": v}
    if isinstance(v, (bytes, bytearray)):
        return {"t": "bytes", "hex": bytes(v).hex()}
    if isinstance(v, str):
        return {"t": "str", "v": v}
    if isinstance(v, (list, tuple)):
        return {"t": "seq", "items": [enc(x) for x in v]}
    if isinstance(v, dict):
        items = sorted(([enc(k), enc(x)] for k, x in v.items()), key=lambda kv: json.dumps(kv[0]))
        return {"t": "map", "items": items}
    return {"t": "unsupported", "kind": type(v).__name__}


def dec(a: dict):
    t = a["t"]
    if t == "null":
        return None
    if t == "bool":
        return bool(a["v"])
    if t == "int":
        return int(a["v"])
    if t == "float":
        v = a["v"]
        if isinstance(v, str):
            return {"nan": float("nan"), "inf": float("inf"), "-inf": float("-inf")}[v]
        return float(v)
    if t == "bytes":
        return bytes.fromhex(a["hex"])
    if t == "str":
        return a["v"]
    if t == "seq":
        return [dec(x) for x in a["items"]]
    raise ValueError(f"unsupported argument of type {t}")


def short(value, limit: int = 120) -> str:
    """Compact, readable form of an encoded value for a mismatch message."""
    if isinstance(value, dict):
        if value.get("t") == "bytes":
            h = value.get("hex", "")
            return f"bytes[{len(h) // 2}] {h[:24]}{'…' if len(h) > 24 else ''}"
        if value.get("t") == "seq":
            items = value.get("items", [])
            return "[" + ", ".join(short(x, 24) for x in items[:4]) + (", …" if len(items) > 4 else "") + "]"
        if "t" in value and "v" in value and not isinstance(value["v"], (dict, list)):
            return repr(value["v"])
    text = json.dumps(value, ensure_ascii=False, default=str)
    return text if len(text) <= limit else text[:limit] + "…"


def args_summary(args: list) -> str:
    return "(" + ", ".join(short(a, 40) for a in args) + ")"


# --------------------------------------------------------------------------- #
# Harvesting calls from the legacy tests
# --------------------------------------------------------------------------- #

def _aliases(tree, module_name: str) -> tuple[set[str], dict[str, str]]:
    """(names bound to the module, local name -> original name for `from mod import x`)."""
    mod_names, from_names = set(), {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                if a.name == module_name:
                    mod_names.add(a.asname or a.name)
        elif isinstance(node, ast.ImportFrom) and node.module == module_name:
            for a in node.names:
                from_names[a.asname or a.name] = a.name
    return mod_names, from_names


def harvest_calls(test_rel: str, test_text: str, module_name: str, fn_names: set[str]) -> list[dict]:
    """Calls of the module's functions inside a test file, with encoded arguments.

    An argument that is the variable of an enclosing `for n in (1, 4, 8)` loop becomes one
    call per element: loop-parametrised tests are the common way to cover pure functions.
    Anything else that is not a literal expression is reported in a `skip` entry."""
    tree = ast.parse(test_text)
    mod_names, from_names = _aliases(tree, module_name)
    out: list[dict] = []
    for fn in [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]:
        bindings = _loop_bindings(fn)
        for node in ast.walk(fn):
            if not isinstance(node, ast.Call):
                continue
            f = node.func
            if isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name) and f.value.id in mod_names:
                name = f.attr
            elif isinstance(f, ast.Name) and f.id in from_names:
                name = from_names[f.id]
            else:
                continue
            if name not in fn_names:
                continue
            if any(isinstance(a, ast.Starred) for a in node.args) or any(kw.arg is None for kw in node.keywords):
                continue
            origin = f"{test_rel}:{fn.name}:{node.lineno}"
            options, ok = [], True
            for a in node.args:
                if isinstance(a, ast.Name) and a.id in bindings:
                    options.append([enc(v) for v in bindings[a.id]])
                    continue
                good, value = _safe_eval(ast.unparse(a))
                if not good:
                    ok = False
                    break
                options.append([enc(value)])
            if not ok:
                out.append({"fn": name, "skip": "argument is not a literal expression"})
                continue
            kw, bad = {}, False
            for k in node.keywords:
                good, value = _safe_eval(ast.unparse(k.value))
                if not good:
                    bad = True
                    break
                kw[k.arg] = enc(value)
            if bad:
                out.append({"fn": name, "skip": "keyword argument is not a literal expression"})
                continue
            total = 1
            for o in options:
                total *= len(o)
            if total > MAX_LOOP_EXPANSION:
                out.append({"fn": name, "skip": "too many loop combinations"})
                continue
            for combo in (itertools.product(*options) if options else [()]):
                out.append({"fn": name, "args": list(combo), "kw": kw, "origin": origin})
    return out


def _loop_bindings(fn) -> dict[str, list]:
    """Variable -> values for `for name in <literal iterable>` loops with few elements."""
    out: dict[str, list] = {}
    for node in ast.walk(fn):
        if isinstance(node, ast.For) and isinstance(node.target, ast.Name):
            good, iterable = _safe_eval(ast.unparse(node.iter))
            if not good:
                continue
            try:
                values = list(iterable)
            except TypeError:
                continue
            if 0 < len(values) <= 64:
                out.setdefault(node.target.id, values)
    return out


def _safe_eval(src: str):
    try:
        value = eval(compile(ast.parse(src, mode="eval"), "<vector>", "eval"), {"__builtins__": {}}, SAFE_NAMES)
        return True, value
    except Exception as e:  # not a literal expression: a name, a fixture, a mock
        return False, f"{type(e).__name__}: {e}"[:120]


def _family(v) -> list:
    if isinstance(v, bool):
        return [True, False]
    if isinstance(v, int):
        return INTS
    if isinstance(v, float):
        return FLOATS
    if isinstance(v, str):
        return STRS
    if isinstance(v, (bytes, bytearray)):
        return BYTES
    if isinstance(v, (list, tuple)):
        if not v:
            return []
        elem = v[0]
        base = _family(elem)[:6]
        if not base:
            return []
        return [type(v)(base), type(v)(base[:2]), type(v)(base[:1] * 3), type(v)([elem] * 5)]
    return []


def _extra_calls(calls: list[dict]) -> list[dict]:
    """Inputs of the same shape as a call the tests already make, one argument varied at a time."""
    first: dict[str, dict] = {}
    for c in calls:
        first.setdefault(c["fn"], c)
    out: list[dict] = []
    for fn, base in first.items():
        made = 0
        for i, arg in enumerate(base["args"]):
            for alt in _family(dec(arg)):
                if made >= MAX_EXTRA_PER_FN:
                    break
                if alt == dec(arg):
                    continue
                new = json.loads(json.dumps(base))
                new["id"] = -1
                new["args"][i] = enc(alt)
                new["origin"] = f"extra:{fn}:arg{i}"
                new.pop("kw", None)
                out.append(new)
                made += 1
    return out


# --------------------------------------------------------------------------- #
# The recording shim (legacy Python, run in a subprocess)
# --------------------------------------------------------------------------- #

SHIM = r'''
import sys, os, json, importlib, inspect

def enc(v):
    if v is None: return {"t": "null"}
    if isinstance(v, bool): return {"t": "bool", "v": v}
    if isinstance(v, int):
        return {"t": "int", "v": v} if -(2**63) <= v <= 2**64 - 1 else {"t": "bigint", "v": str(v)}
    if isinstance(v, float):
        if v != v: return {"t": "float", "v": "nan"}
        if v == float("inf"): return {"t": "float", "v": "inf"}
        if v == float("-inf"): return {"t": "float", "v": "-inf"}
        return {"t": "float", "v": v}
    if isinstance(v, (bytes, bytearray)): return {"t": "bytes", "hex": bytes(v).hex()}
    if isinstance(v, str): return {"t": "str", "v": v}
    if isinstance(v, (list, tuple)): return {"t": "seq", "items": [enc(x) for x in v]}
    if isinstance(v, dict):
        items = sorted(([enc(k), enc(x)] for k, x in v.items()), key=lambda kv: json.dumps(kv[0]))
        return {"t": "map", "items": items}
    return {"t": "unsupported", "kind": type(v).__name__}

def dec(a):
    t = a["t"]
    if t == "null": return None
    if t == "bool": return bool(a["v"])
    if t == "int": return int(a["v"])
    if t == "float":
        v = a["v"]
        if isinstance(v, str):
            return {"nan": float("nan"), "inf": float("inf"), "-inf": float("-inf")}[v]
        return float(v)
    if t == "bytes": return bytes.fromhex(a["hex"])
    if t == "str": return a["v"]
    if t == "seq": return [dec(x) for x in a["items"]]
    raise ValueError("unsupported argument of type %s" % t)

def main():
    module_name, pythonpath, prelude_file = sys.argv[1], sys.argv[2], sys.argv[3]
    for p in reversed(pythonpath.split(os.pathsep)):
        if p and p not in sys.path:
            sys.path.insert(0, p)
    if prelude_file and os.path.getsize(prelude_file):
        exec(compile(open(prelude_file, encoding="utf-8").read(), "<rw-prelude>", "exec"), {})
    try:
        mod = importlib.import_module(module_name)
    except Exception as e:
        sys.stdout.write(json.dumps({"import_error": "%s: %s" % (type(e).__name__, e)}) + "\n")
        return
    calls = json.load(sys.stdin)
    for c in calls:
        try:
            fn = getattr(mod, c["fn"])
            args = [dec(a) for a in c.get("args", [])]
            kw = {k: dec(v) for k, v in c.get("kw", {}).items()}
            sig = inspect.signature(fn)
            bound = sig.bind(*args, **kw)
            bound.apply_defaults()
            eff = []
            for p in sig.parameters.values():
                if p.kind in (inspect.Parameter.POSITIONAL_ONLY, inspect.Parameter.POSITIONAL_OR_KEYWORD):
                    eff.append(bound.arguments[p.name])
                elif p.name in bound.arguments:
                    raise ValueError("variadic parameter")
            out = {"id": c["id"], "args": [enc(x) for x in eff]}
            try:
                out["result"] = enc(fn(*args, **kw))
            except Exception as e:
                out["error"] = type(e).__name__
                out["message"] = str(e)[:200]
        except Exception as e:
            out = {"id": c.get("id"), "status": "unsupported: %s" % e}
        sys.stdout.write(json.dumps(out) + "\n")
        sys.stdout.flush()

main()
'''


def _run_shim(cfg, port, calls: list[dict], workdir: Path) -> tuple[dict[int, dict], str | None]:
    """One recording run. Returns (results by id, fatal error)."""
    module_dir = Path(port.module.path).resolve().parent
    paths = [str(module_dir)] + [str(Path(cfg.root) / p) for p in cfg.source_pythonpath]
    prelude = workdir / "prelude.py"
    prelude.write_text(cfg.source_prelude or "", encoding="utf-8")
    try:
        proc = subprocess.run(
            cfg.resolved_source_python_cmd() + [str(workdir / "shim.py"), port.module_name,
                                                os.pathsep.join(paths), str(prelude)],
            input=json.dumps(calls), capture_output=True, text=True, timeout=SHIM_TIMEOUT,
            cwd=str(Path(cfg.root).resolve()))
    except (OSError, subprocess.TimeoutExpired) as e:
        return {}, f"legacy shim failed to run: {type(e).__name__}: {e}"
    results: dict[int, dict] = {}
    fatal = None
    for line in proc.stdout.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        if "import_error" in row:
            fatal = f"legacy module could not be imported: {row['import_error'][:200]}"
        elif isinstance(row.get("id"), int):
            results[row["id"]] = row
    if not results and fatal is None:
        tail = (proc.stderr or proc.stdout).strip().splitlines()[-1:] or ["no output"]
        fatal = f"legacy shim failed: {tail[0][:200]}"
    return results, fatal


def _write_shim(workdir: Path) -> None:
    (workdir / "shim.py").write_text(SHIM, encoding="utf-8")


# --------------------------------------------------------------------------- #
# Recording
# --------------------------------------------------------------------------- #

def vectors_path(cfg, port) -> Path:
    return cfg.resolved_state_dir() / "vectors" / (str(port.module_rel).replace("/", "__") + ".json")


def _git_stamp(root: Path) -> dict:
    def git(*args):
        try:
            return subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True,
                                  timeout=20).stdout.strip()
        except Exception:
            return ""
    import hashlib
    return {"commit": git("rev-parse", "HEAD") or None, "dirty": bool(git("status", "--porcelain"))}


def record_vectors(cfg, port, refresh: bool = False) -> dict:
    """The recorded document for a unit, recording it from the legacy module when missing."""
    path = vectors_path(cfg, port)
    if path.exists() and not refresh:
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            pass
    path.parent.mkdir(parents=True, exist_ok=True)
    workdir = path.parent
    _write_shim(workdir)
    import hashlib

    fn_names = {f.name for f in port.module.functions}
    raw: list[dict] = []
    for tf in port.tests:
        try:
            raw.extend(harvest_calls(tf.rel, tf.text, port.module_name, fn_names))
        except SyntaxError:
            continue
    calls, skipped = [], Counter()
    for rc in raw:
        if "skip" in rc:
            skipped[rc["skip"]] += 1
            continue
        calls.append({"id": len(calls), **{k: rc[k] for k in ("fn", "args", "kw", "origin")}})
    base = [c for c in calls if c["fn"] not in set(cfg.vector_exclude) and not c["kw"]]
    extras = _extra_calls(base) if cfg.vector_extra else []
    for c in extras:
        calls.append({"id": len(calls), **{k: c[k] for k in ("fn", "args", "origin")}})
    first, fatal = _run_shim(cfg, port, calls, workdir)
    second, _ = _run_shim(cfg, port, calls, workdir) if not fatal else ({}, None)

    vectors, stats = [], Counter()
    for c in calls:
        a, b = first.get(c["id"]), second.get(c["id"])
        if c["fn"] in set(cfg.vector_exclude):
            stats["excluded by config"] += 1
            continue
        if a is None or b is None:
            stats["no result from the legacy module"] += 1
            continue
        if "status" in a or "status" in b:
            stats["unsupported signature"] += 1
            continue
        vector = {"id": len(vectors), "fn": c["fn"], "args": a["args"], "origin": c["origin"]}
        if any(x.get("t") in ("unsupported", "bigint") for x in a["args"]):
            stats["argument cannot be encoded"] += 1
            continue
        if "error" in a and "error" in b:
            if a["error"] == b["error"]:
                vector["legacy"] = {"error": a["error"], "message": a.get("message", "")}
                vector["status"] = "raises"
            else:
                vector["legacy"] = {"error": a["error"]}
                vector["status"] = "unstable"
        elif "error" in a or "error" in b:
            vector["legacy"] = {"error": (a.get("error") or b.get("error"))}
            vector["status"] = "unstable"
        elif a["result"] == b["result"]:
            vector["legacy"] = {"result": a["result"]}
            vector["status"] = "comparable"
        else:
            vector["legacy"] = {"result": a["result"], "second": b["result"]}
            vector["status"] = "nondeterministic"
        stats[vector["status"]] += 1
        vectors.append(vector)
    doc = {
        "migration": "python-rust", "module": port.module_rel, "module_name": port.module_name,
        "recorded_from": {
            **_git_stamp(Path(cfg.root).resolve()),
            "python": sys.version.split()[0],
            "note": "recorded from the legacy module only; the port is replayed against these",
            "tests": [{"path": tf.rel, "sha256": hashlib.sha256(tf.text.encode("utf-8")).hexdigest()[:12]}
                      for tf in port.tests],
        },
        "stats": {**dict(skipped), **dict(stats), "harvested": len(raw), "generated": len(extras),
                  "fatal": fatal},
        "vectors": vectors,
    }
    path.write_text(json.dumps(doc, indent=1, ensure_ascii=False), encoding="utf-8")
    return doc


# --------------------------------------------------------------------------- #
# The dispatcher, generated from the port's own signatures
# --------------------------------------------------------------------------- #

RWVEC_PRELUDE = r'''
#[allow(dead_code, unused_variables, unused_mut, unused_imports)]
pub mod rwvec {
    use serde_json::{Value, json};

    fn hx(bytes: &[u8]) -> String {
        let mut s = String::new();
        for b in bytes { s.push_str(&format!("{:02x}", b)); }
        s
    }
    fn unhx(s: &str) -> Vec<u8> {
        (0..s.len()).step_by(2).map(|i| u8::from_str_radix(&s[i..i + 2], 16).unwrap_or(0)).collect()
    }
    fn dec_int(v: &Value) -> i64 { v["v"].as_i64().unwrap_or(0) }
    fn dec_uint(v: &Value) -> u64 { v["v"].as_u64().unwrap_or(0) }
    fn dec_bool(v: &Value) -> bool { v["v"].as_bool().unwrap_or(false) }
    fn dec_float(v: &Value) -> f64 {
        match &v["v"] {
            Value::String(s) => match s.as_str() { "nan" => f64::NAN, "inf" => f64::INFINITY, _ => f64::NEG_INFINITY },
            _ => v["v"].as_f64().unwrap_or(0.0),
        }
    }
    fn dec_str(v: &Value) -> String { v["v"].as_str().unwrap_or("").to_string() }
    fn dec_bytes(v: &Value) -> Vec<u8> { unhx(v["hex"].as_str().unwrap_or("")) }
    fn dec_seq_int(v: &Value) -> Vec<i64> { v["items"].as_array().map(|a| a.iter().map(dec_int).collect()).unwrap_or_default() }
    fn dec_seq_str(v: &Value) -> Vec<String> { v["items"].as_array().map(|a| a.iter().map(dec_str).collect()).unwrap_or_default() }
    fn dec_seq_bool(v: &Value) -> Vec<bool> { v["items"].as_array().map(|a| a.iter().map(dec_bool).collect()).unwrap_or_default() }
    fn enc_bool(b: bool) -> Value { json!({"t": "bool", "v": b}) }
    fn enc_float(f: f64) -> Value {
        if f.is_nan() { json!({"t": "float", "v": "nan"}) }
        else if f.is_infinite() { json!({"t": "float", "v": if f > 0.0 { "inf" } else { "-inf" }}) }
        else { json!({"t": "float", "v": f}) }
    }
    fn enc_str(s: &str) -> Value { json!({"t": "str", "v": s}) }
    fn enc_bytes(b: &[u8]) -> Value { json!({"t": "bytes", "hex": hx(b)}) }

    pub fn run() {
        std::panic::set_hook(Box::new(|_| {}));
        let path = std::env::args().nth(1).expect("vectors file");
        let vectors: Vec<Value> = serde_json::from_str(&std::fs::read_to_string(&path).expect("read vectors"))
            .expect("parse vectors");
        let mut out = String::new();
        for v in vectors {
            let id = v["id"].as_u64().unwrap_or(0);
            let name = v["fn"].as_str().unwrap_or("").to_string();
            let args: Vec<Value> = v["args"].as_array().cloned().unwrap_or_default();
            let attempted = std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| -> Value {
                match name.as_str() {
'''

RWVEC_MAIN = r'''
                    _ => json!({"unsupported": true, "why": "unknown function"}),
                }
            }));
            let r = match attempted {
                Ok(r) => r,
                Err(payload) => {
                    let msg = if let Some(s) = payload.downcast_ref::<String>() { s.clone() }
                              else if let Some(s) = payload.downcast_ref::<&str>() { s.to_string() }
                              else { String::new() };
                    json!({"panic": true, "message": msg})
                }
            };
            out.push_str(&json!({"id": id, "result": r}).to_string());
            out.push('\n');
        }
        print!("{out}");
    }
}
'''

RWVEC_BIN = "fn main() { rw_candidate::rwvec::run(); }\n"


def _normalize_type(ty: str) -> str:
    ty = re.sub(r"&\s*'(?:\w+\s+)?(?:mut\s+)?", "&", ty.strip())
    ty = re.sub(r"\s+", " ", ty)
    for prefix in STD_PREFIXES:
        ty = ty.replace(prefix + "vec::Vec", "Vec").replace(prefix + "string::String", "String")
        ty = ty.replace(prefix + "option::Option", "Option").replace(prefix + "result::Result", "Result")
        ty = ty.replace(prefix + "collections::HashMap", "HashMap").replace(prefix + "collections::BTreeMap", "BTreeMap")
    return ty


def parse_type(ty: str) -> tuple[str, list[str]]:
    """(head, arguments) of a type text: `&[u8]` -> ('&', ['[u8]']), `Vec<u8>` -> ('Vec', ['u8'])."""
    ty = _normalize_type(ty)
    if ty.startswith("&mut "):
        return "&mut", [ty[5:].strip()]
    if ty.startswith("&"):
        return "&", [ty[1:].strip()]
    m = re.match(r"^([A-Za-z_][A-Za-z0-9_]*)\s*<(.*)>$", ty, re.S)
    if m:
        return m.group(1), split_args(m.group(2))
    if ty.startswith("[") and ty.endswith("]"):
        parts = split_args(ty[1:-1], ";")
        return ("[]" if len(parts) == 1 else "[;n]", parts)
    if ty.startswith("("):
        return "()", split_args(ty[1:-1])
    return ty, []


def split_args(text: str, sep: str = ",") -> list[str]:
    parts, depth, cur = [], 0, []
    for ch in text:
        if ch in "(<[{":
            depth += 1
        elif ch in ")>]}" :
            depth -= 1
        if ch == sep and depth == 0:
            parts.append("".join(cur))
            cur = []
        else:
            cur.append(ch)
    parts.append("".join(cur))
    return [p.strip() for p in parts if p.strip()]


def _parse_param(p: str) -> tuple[str, str] | None:
    p = p.strip()
    if p in ("self", "mut self", "self: Self") or ":" not in p:
        return None
    name, ty = p.split(":", 1)
    name = name.strip()
    if name.startswith("mut "):
        name = name[4:].strip()
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name):
        return None
    return name, ty.strip()


def _elem(args: list[str]) -> str:
    """Element type of a sequence, with references and lifetimes removed (`&'a str` -> `str`)."""
    if not args:
        return ""
    head, inner = parse_type(args[0])
    return inner[0] if head in ("&", "&mut") and inner else args[0]


def _dec(ty: str, j: str, idx: int):
    """Declarations and the call expression for one parameter of type `ty`, read from `j`.
    Returns None when the type is not supported. Reference parameters get owned storage
    first, so borrows stay valid for the length of the call."""
    head, args = parse_type(ty)
    v = f"a{idx}"
    if head in INT_TYPES:
        fn = "dec_int" if head[0] == "i" else "dec_uint"
        return [f"let {v}: {head} = {fn}(&{j}) as {head};"], v
    if head == "bool":
        return [f"let {v}: bool = dec_bool(&{j});"], v
    if head in ("f32", "f64"):
        return [f"let {v}: {head} = dec_float(&{j}) as {head};"], v
    if head == "String":
        return [f"let {v}: String = dec_str(&{j});"], v
    if head == "str":
        return [f"let {v}: String = dec_str(&{j});"], f"&{v}"
    if head in ("Vec", "[]", "[;n]") and args and _elem(args) == "u8":
        return [f"let {v}: Vec<u8> = dec_bytes(&{j});"], v if head in ("Vec", "[;n]") else f"&{v}"
    if head in ("Vec", "[]") and args and _elem(args) in INT_TYPES:
        t = _elem(args)
        expr = f"dec_seq_int(&{j}).into_iter().map(|x| x as {t}).collect()"
        return [f"let {v}: Vec<{t}> = {expr};"], v if head == "Vec" else f"&{v}"
    if head in ("Vec", "[]") and args and _elem(args) in ("String", "str", "bool"):
        name = _elem(args)
        if name == "str":  # a sequence of string references: owned storage plus a borrowed view
            return [f"let {v}: Vec<String> = dec_seq_str(&{j});",
                    f"let {v}_v: Vec<&str> = {v}.iter().map(|s| s.as_str()).collect();"], \
                f"{v}_v" if head == "Vec" else f"&{v}_v"
        fn = "dec_seq_bool" if name == "bool" else "dec_seq_str"
        return [f"let {v}: Vec<{name}> = {fn}(&{j});"], v if head == "Vec" else f"&{v}"
    if head == "Option" and args:
        inner = _dec(args[0], j, idx)
        if inner is None:
            return None
        decls, call = inner
        m = re.match(r"let a\d+: (.+?) = ", decls[0])
        if not m:
            return None
        owned = m.group(1)
        return [*decls, f"let {v}_o: Option<{owned}> = if {j}.is_null() {{ None }} else {{ Some({call}) }};"], \
            f"{v}_o"
    if head in ("&", "&mut"):
        inner = _dec(args[0], j, idx)
        if inner is None:
            return None
        decls, call = inner
        if call.startswith("&") or call.endswith("_v"):
            return decls, call
        return decls, f"&{call}" if head == "&" else f"&mut {call}"
    return None


def _enc(ty: str, v: str) -> str | None:
    head, args = parse_type(ty)
    if not ty.strip() or (head == "()" and not args):
        return "Value::Null"
    if head == "bool":
        return f"enc_bool({v})"
    if head in INT_TYPES:
        return f'json!({{"t": "int", "v": {v}}})'
    if head == "f32":
        return f"enc_float({v} as f64)"
    if head == "f64":
        return f"enc_float({v})"
    if head == "String":
        return f"enc_str(&{v})"
    if head == "str":
        return f"enc_str({v})"
    if head in ("Vec", "[]") and args:
        elem = _elem(args)
        if elem == "u8":
            return f"enc_bytes(&{v})"
        if elem in INT_TYPES:
            return (f'json!({{"t": "seq", "items": {v}.iter().map(|x| json!({{"t": "int", "v": *x}}))'
                    f'.collect::<Vec<Value>>()}})')
        if elem in ("String", "str"):
            return f'json!({{"t": "seq", "items": {v}.iter().map(|x| enc_str(x)).collect::<Vec<Value>>()}})'
        if elem == "bool":
            return f'json!({{"t": "seq", "items": {v}.iter().map(|x| enc_bool(*x)).collect::<Vec<Value>>()}})'
    if head == "Option" and args:
        inner = _enc(args[0], "x")
        return f"match {v} {{ Some(x) => {inner}, None => Value::Null }}" if inner else None
    if head == "Result" and len(args) == 2:
        inner = _enc(args[0], "x")
        return (f'match {v} {{ Ok(x) => json!({{"ok": {inner}}}), '
                f'Err(e) => json!({{"err": format!("{{:?}}", e)}}) }}') if inner else None
    if head == "()" and args:
        parts = [_enc(a, f"{v}.{i}") for i, a in enumerate(args)]
        return f'json!({{"t": "seq", "items": [{", ".join(parts)}]}})' if all(parts) else None
    if head in ("HashMap", "BTreeMap") and len(args) == 2 and _elem(args[:1]) == "String":
        inner = _enc(args[1], "x")
        return (f'{{ let mut o = serde_json::Map::new(); for (k, x) in {v}.iter() '
                f'{{ o.insert(k.clone(), {inner}); }} Value::Object(o) }}') if inner else None
    if head in ("&", "&mut"):
        return _enc(args[0], f"*{v}" if args[0] in INT_TYPES | {"bool", "f32", "f64"} else v)
    return None


def _arm(py, rf: RustFn, notes: list[str]) -> str | None:
    if any(p.startswith(("*", "**")) for p in py.params):
        notes.append(f"{py.name}: variable argument list, not driven")
        return None
    params = rf.param_list()
    if len(params) != py.positional:
        notes.append(f"{py.name}: signature differs (port takes {len(params)} argument(s), the legacy "
                     f"function {py.positional}), not driven")
        return None
    decls, call_args = [], []
    for idx, p in enumerate(params):
        parsed = _parse_param(p)
        got = _dec(parsed[1], f"args[{idx}]", idx) if parsed else None
        if got is None:
            notes.append(f"{py.name}: parameter `{p}` is not supported by the differential harness")
            return None
        decls += got[0]
        call_args.append(got[1])
    result = _enc(rf.ret, "r")
    if result is None:
        notes.append(f"{py.name}: return type `{rf.ret or '()'}` is not supported by the differential harness")
        return None
    target = "::".join(["super", *rf.path, rf.name])
    body = "\n".join("            " + s for s in decls + [f"let r = {target}({', '.join(call_args)});", result])
    return f'                    "{py.name}" => {{\n{body}\n                    }}'


def dispatcher_source(port, rust_text: str) -> tuple[str, list[str]]:
    """The `rwvec` module, or "" when nothing can be driven. Notes explain every skip."""
    rust = parse_rust(rust_text)
    notes: list[str] = []
    free: dict[str, RustFn] = {}
    for f in rust.fns:
        if f.is_test or f.is_method or f.in_tests:
            continue
        if f.generic:
            notes.append(f"{f.name}: generic function, not driven")
            continue
        if f.path and not f.is_pub:
            notes.append(f"{f.name}: inside a private module, not callable from the harness")
            continue
        free.setdefault(_norm(f.name), f)
    arms = []
    for pf in port.module.functions:
        rf = free.get(_norm(pf.name))
        if rf is None:
            if not any(n.startswith(pf.name + ":") for n in notes):
                notes.append(f"{pf.name}: not a free function in the port, not driven")
            continue
        arm = _arm(pf, rf, notes)
        if arm:
            arms.append(arm)
    if not arms:
        return "", notes
    return RWVEC_PRELUDE + "\n".join(arms) + RWVEC_MAIN, notes


# --------------------------------------------------------------------------- #
# Replay and compare
# --------------------------------------------------------------------------- #

def _judge(legacy: dict, rust: dict):
    """(kind, message): 'same' | 'mismatch' | 'unsupported'."""
    rust_value = rust.get("result", rust)
    if isinstance(rust_value, dict) and "panic" in rust_value:
        port_fails, port_desc = True, f"panics ({str(rust_value.get('message', ''))[:80]})"
    elif isinstance(rust_value, dict) and "err" in rust_value:
        port_fails, port_desc = True, f"returns Err({short(rust_value['err'], 60)})"
    elif rust_value == {"unsupported": True, "why": "unknown function"} or (
            isinstance(rust_value, dict) and rust_value.get("t") == "unsupported"):
        return "unsupported", ""
    else:
        if isinstance(rust_value, dict) and "ok" in rust_value:
            rust_value = rust_value["ok"]
        port_fails, port_desc = False, short(rust_value)
    legacy_fails = "error" in legacy
    if legacy_fails and port_fails:
        return "same", ""
    if legacy_fails:
        return "mismatch", f"legacy raises {legacy['error']}; port returns {port_desc}"
    if port_fails:
        return "mismatch", f"legacy returns {short(legacy['result'])}; port {port_desc}"
    if legacy["result"] == rust_value:
        return "same", ""
    return "mismatch", f"legacy {short(legacy['result'])} vs port {short(rust_value)}"


def compare(cfg, port, rust_text: str) -> tuple[bool, list[str], list[str], str]:
    """(ok, violations, warnings, summary) of replaying the recorded calls against the port."""
    doc = record_vectors(cfg, port)
    stats = doc.get("stats", {})
    if stats.get("fatal"):
        return (not cfg.require_differential), [], [f"no oracle: {stats['fatal']}"], "differential: no oracle"
    comparable = [v for v in doc["vectors"] if v["status"] in ("comparable", "raises")]
    if not comparable:
        return (not cfg.require_differential), [], [
            f"no recorded call could be compared: {json.dumps(stats, default=str)}"], "differential: no oracle"
    code, notes = dispatcher_source(port, rust_text)
    if not code:
        return (not cfg.require_differential), [], [f"not driven: {n}" for n in notes], \
            "differential: the harness could not call the port"
    crate = crate_dir(cfg, "-diff")
    write_crate(crate, rust_text.rstrip("\n") + "\n\n" + code, cfg, RWVEC_BIN)
    try:
        proc = cargo(["build", "-q", "--bin", "rwvec"], crate, cfg, cfg.rust_timeout)
    except (OSError, subprocess.TimeoutExpired) as e:
        return (not cfg.require_differential), [], notes + [f"could not build the replay binary: {e}"], \
            "differential: replay binary not built"
    if proc.returncode != 0:
        errors = [ln.strip() for ln in (proc.stdout + proc.stderr).splitlines() if "error" in ln][:3]
        detail = "; ".join(e[:200] for e in errors)
        return (not cfg.require_differential), [], notes + [
            f"the replay binary does not compile (harness limitation): {detail}"], \
            "differential: replay binary does not compile"
    calls = [{"id": v["id"], "fn": v["fn"], "args": v["args"]} for v in comparable]
    calls_file = crate / "calls.json"
    calls_file.write_text(json.dumps(calls), encoding="utf-8")
    binary = Path(cargo_env(cfg)["CARGO_TARGET_DIR"]) / "debug" / "rwvec"
    try:
        run = subprocess.run([str(binary), str(calls_file)], capture_output=True, text=True,
                             timeout=RUN_TIMEOUT, cwd=str(crate))
    except (OSError, subprocess.TimeoutExpired) as e:
        return (not cfg.require_differential), [], notes + [f"the replay binary failed to run: {e}"], \
            "differential: replay binary failed"
    got: dict[int, dict] = {}
    for line in run.stdout.splitlines():
        try:
            row = json.loads(line)
            got[int(row["id"])] = row
        except (json.JSONDecodeError, KeyError, TypeError, ValueError):
            continue
    mismatches, unsupported = [], 0
    for v in comparable:
        r = got.get(v["id"])
        if r is None:
            mismatches.append(f"{v['fn']}{args_summary(v['args'])}: no result; the port stopped or crashed "
                              f"before this call")
            continue
        kind, message = _judge(v["legacy"], r)
        if kind == "mismatch":
            mismatches.append(f"{v['fn']}{args_summary(v['args'])}: {message}")
        elif kind == "unsupported":
            unsupported += 1
    total = len(comparable)
    same = total - len(mismatches) - unsupported
    warnings = [f"not driven: {n}" for n in notes]
    if unsupported:
        warnings.append(f"{unsupported} call(s) returned a value the harness cannot encode")
    if mismatches:
        return False, mismatches[:25], warnings, f"differential: {len(mismatches)} of {total} recorded call(s) differ"
    return True, [], warnings, f"differential: {same} recorded call(s) agree with the legacy module"
