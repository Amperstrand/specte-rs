#!/usr/bin/env python3
"""EXP-C step 1: a typed Rust skeleton of one legacy Python module, made before any model is called.

The skeleton is the part of a port that needs no model. As in the Program Skeletons paper
(arXiv:2504.07483, sections 2 and 4.1) it keeps the scopes, their names and the function
signatures; every function body and every test body is a hole.

    skeleton_rs.py emit    --root <legacy root> --module src/rng.py [--vectors <calls.json>]
                           [--deps 'sha2 = "0.10"'] --out <dir> [--commit <sha>]
    skeleton_rs.py measure --skeleton <lib.rs> --final <port.rs> [--json <file>]
    skeleton_rs.py survey  --root <legacy root> --modules src/rng.py ... [--vectors-dir <dir>] [--json <file>]

`emit` writes a crate (Cargo.toml, src/lib.rs) whose holes are `todo!()`, and skeleton.json.
Where a type comes from, in this order: an annotation; the calls recorded from the legacy
module by the rewrite harness (`rw vectors`); a literal at a call site in a test that imports
the module (a lambda that a test assigns over the function gives the return type and, where the
lambda multiplies it with bytes or passes it to `range()`, a parameter type); a default value;
what the body does with a name (a name passed to a typed function, a literal assignment, a
name multiplied with bytes, `len()`, a comparison). A type none of these gives is a hole in the
signature and is counted: the skeleton does not guess.

`measure` compares a skeleton with a finished port: the share of the port's code tokens that
stand in the skeleton in the same order (a longest common subsequence), the share of its named
items, and whether its signatures agree with the skeleton's.

`survey` runs the typing on several modules and prints how many signatures come out complete.

Nothing here calls a model, runs the legacy code or writes into the legacy checkout. The
recorded calls are read for their types only: no recorded result is copied into the skeleton,
so the differential gate of the harness stays an oracle the model has not seen.
"""

from __future__ import annotations

import argparse
import ast
import json
import re
import sys
from pathlib import Path

HARNESS = Path(__file__).resolve().parents[1] / "rewrite-harness"
if str(HARNESS) not in sys.path:
    sys.path.insert(0, str(HARNESS))

from rewrite import contracts_rs  # noqa: E402  (the harness's own Rust scanner: reused, not rewritten)

RUST_KEYWORDS = {"as", "break", "const", "continue", "crate", "dyn", "else", "enum", "extern", "false", "fn",
                 "for", "if", "impl", "in", "let", "loop", "match", "mod", "move", "mut", "pub", "ref", "return",
                 "self", "Self", "static", "struct", "super", "trait", "true", "type", "unsafe", "use", "where",
                 "while", "async", "await", "box", "try", "abstract", "become", "do", "final", "macro", "override",
                 "priv", "typeof", "unsized", "virtual", "yield"}
INT_PARAM = "u64"      # the convention for a Python int never seen negative; any negative value gives i64
ANY = ("any", None)
MISSING = object()
PY_NAMES = ("int", "bool", "float", "str", "bytes", "list", "tuple", "dict", "set")


# --------------------------------------------------------------------------- #
# types
# --------------------------------------------------------------------------- #

def lit_ty(v):
    if isinstance(v, bool):
        return ("bool", None)
    if isinstance(v, int):
        return ("intneg" if v < 0 else "int", None)
    if isinstance(v, float):
        return ("float", None)
    if isinstance(v, str):
        return ("str", None)
    if isinstance(v, (bytes, bytearray)):
        return ("bytes", None)
    if v is None:
        return ("none", None)
    if isinstance(v, (list, tuple)):
        return ("list", join([lit_ty(x) for x in v]))
    return None


def join(types):
    """One type for several observations. `None` is no information; ('any', None) is a conflict."""
    types = [t for t in types if t is not None]
    if not types:
        return None
    if all(t == types[0] for t in types):
        return types[0]
    kinds = {t[0] for t in types}
    if kinds <= {"int", "intneg"}:
        return ("intneg", None)
    if "none" in kinds and len(kinds) == 2:
        return ("option", next(t for t in types if t[0] != "none"))
    if len(kinds) == 1:
        elems = {t[1] for t in types}
        return (types[0][0], None if None in elems else join(list(elems)))
    return ANY


def vec_type(a: dict):
    """The harness's encoding of a recorded value (rewrite/vectors.py `enc`) as a type."""
    t = a.get("t")
    if t == "int":
        return ("intneg" if a.get("v", 0) < 0 else "int", None)
    if t in ("bytes", "bool", "str", "float"):
        return (t, None)
    if t == "null":
        return ("none", None)
    if t == "seq":
        return ("list", join([vec_type(x) for x in a.get("items", [])]))
    if t == "map":
        items = a.get("items", [])
        return ("dict", (join([vec_type(k) for k, _ in items]), join([vec_type(v) for _, v in items])))
    return ANY


def rust_ty(t, ret=False):
    """The Rust spelling of a type, borrowed in a parameter and owned in a return; None when unknown."""
    if t is None or t[0] in ("any", "obj"):
        return None
    k, e = t
    simple = {"int": INT_PARAM, "intneg": "i64", "bool": "bool", "float": "f64", "none": "()"}
    if k in simple:
        return simple[k]
    if k == "bytes":
        return "Vec<u8>" if ret else "&[u8]"
    if k == "str":
        return "String" if ret else "&str"
    if k == "option":
        inner = rust_ty(e, ret)
        return f"Option<{inner}>" if inner else None
    if k in ("list", "set"):
        el = rust_ty(e)
        if el is None:
            return None
        if k == "list":
            return f"Vec<{el}>" if ret else f"&[{el}]"
        return f"HashSet<{el}>" if ret else f"&HashSet<{el}>"
    if k == "tuple":
        if not e:
            return None
        parts = [rust_ty(x) for x in e]
        if any(p is None for p in parts):
            return None
        return "(" + ", ".join(parts) + ("," if len(parts) == 1 else "") + ")"
    if k == "dict":
        if not e or e[0] is None or e[1] is None:
            return None
        kt, vt = rust_ty(e[0]), rust_ty(e[1])
        if kt is None or vt is None:
            return None
        return f"HashMap<{kt}, {vt}>" if ret else f"&HashMap<{kt}, {vt}>"
    return None


def family(rust: str) -> str:
    """A coarse class of a Rust type spelling, for comparing a skeleton with a port."""
    r = re.sub(r"\bmut\s+", "", (rust or "").strip())
    if r in contracts_rs._INT_TYPES:
        return "int"
    if re.fullmatch(r"&?\s*(\[u8\]|Vec\s*<\s*u8\s*>|\[u8\s*;\s*\d+\])", r):
        return "bytes"
    if re.fullmatch(r"&?\s*str", r) or r == "String":
        return "str"
    if re.fullmatch(r"(Result|Option)\s*<.*>", r, re.S):
        return r.split("<", 1)[0].lower()
    return r or "()"


# --------------------------------------------------------------------------- #
# small helpers
# --------------------------------------------------------------------------- #

def dotted(rel: str) -> str:
    parts = list(Path(rel).with_suffix("").parts)
    if parts and parts[0] == "src":
        parts = parts[1:]
    if parts and parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts)


def safe_value(n, consts):
    """A Python value for a module-level expression made of literals and earlier module values."""
    if isinstance(n, ast.Constant):
        return n.value
    if isinstance(n, ast.Name) and n.id in consts and consts[n.id][0] is not None:
        return consts[n.id][0]
    if isinstance(n, ast.UnaryOp) and isinstance(n.op, ast.USub):
        v = safe_value(n.operand, consts)
        return -v if isinstance(v, (int, float)) else None
    if isinstance(n, ast.BinOp):
        a, b = safe_value(n.left, consts), safe_value(n.right, consts)
        try:
            if isinstance(n.op, ast.Mult):
                return a * b
            if isinstance(n.op, ast.Add):
                return a + b
            if isinstance(n.op, ast.Sub):
                return a - b
            if isinstance(n.op, ast.LShift):
                return a << b
            if isinstance(n.op, ast.RShift):
                return a >> b
            if isinstance(n.op, ast.BitOr):
                return a | b
            if isinstance(n.op, ast.BitAnd):
                return a & b
            if isinstance(n.op, ast.FloorDiv):
                return a // b
        except Exception:
            return None
    return None


def esc_bytes(b: bytes) -> str:
    out = []
    for x in b:
        c = chr(x)
        out.append('\\"' if c == '"' else "\\\\" if c == "\\" else c if 32 <= x < 127 else "\\x%02x" % x)
    return 'b"' + "".join(out) + '"'


def esc_str(s: str) -> str:
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n") + '"'


def rid(name: str) -> str:
    return "r#" + name if name in RUST_KEYWORDS else name


def base_name(b) -> str:
    return getattr(b, "id", getattr(b, "attr", "?"))


def is_test_case(cls: ast.ClassDef) -> bool:
    return any("TestCase" in base_name(b) for b in cls.bases)


# --------------------------------------------------------------------------- #
# the module and its tests
# --------------------------------------------------------------------------- #

class Skeleton:
    """Everything the skeleton knows about one module, before any Rust is written."""

    def __init__(self, root: Path, rel: str, vectors: dict | None = None):
        self.root, self.rel, self.name = root, rel, dotted(rel)
        self.path = root / rel
        self.tree = ast.parse(self.path.read_text(encoding="utf-8"), filename=str(self.path))
        self.functions: dict[str, ast.FunctionDef] = {}
        self.classes: dict[str, ast.ClassDef] = {}
        self.consts: dict[str, tuple] = {}      # name -> (value, type, line)
        self.const_order: list[str] = []
        self.imports: list[tuple[str, int, bool]] = []   # (module, line, firmware sibling)
        self.collect()
        # typing facts
        self.sig: dict[str, list[str]] = {f: self.param_names(n) for f, n in self.functions.items()}
        self.ptype: dict[tuple, tuple] = {}
        self.psrc: dict[tuple, str] = {}
        self.ltype: dict[tuple, tuple] = {}
        self.rcand: dict[str, list] = {f: [] for f in self.functions}
        self.rtype: dict[str, tuple] = {}
        self.runknown: set[str] = set()
        self.errs: dict[str, set] = {}
        self.mutable: set[tuple] = set()
        self.calls: dict[str, list] = {}
        self.gdeclared: dict[str, set] = {}
        self.gwrites: dict[str, set] = {}
        self.io: set[str] = set()
        self.variadic: set[str] = set()
        self.tests: list[dict] = []
        self.test_files: list[str] = []
        self.nvec: dict[str, int] = {}
        self.load_vectors(vectors)
        self.scan_tests()

    # -- inventory ---------------------------------------------------------- #

    def collect(self):
        def top(body):
            for n in body:
                yield n
                if isinstance(n, (ast.Try, ast.If, ast.With)):
                    for field in ("body", "orelse", "finalbody"):
                        sub = getattr(n, field, None)
                        if isinstance(sub, list):
                            yield from sub
                if isinstance(n, ast.Try):      # `except: def fallback(...)`
                    for h in n.handlers:
                        yield from h.body
        for n in top(self.tree.body):
            if isinstance(n, ast.FunctionDef):
                self.functions[n.name] = n
            elif isinstance(n, ast.ClassDef):
                self.classes[n.name] = n
            elif isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name):
                v = safe_value(n.value, self.consts)
                name = n.targets[0].id
                self.consts[name] = (v, lit_ty(v), n.lineno)
                self.const_order.append(name)
            elif isinstance(n, ast.Import):
                for a in n.names:
                    self.imports.append((a.name, n.lineno, self.is_sibling(a.name)))
            elif isinstance(n, ast.ImportFrom) and n.module:
                self.imports.append((n.module, n.lineno, self.is_sibling(n.module)))
        self.doc = (ast.get_docstring(self.tree) or "").strip()

    def is_sibling(self, module: str) -> bool:
        p = self.root / "src" / module.replace(".", "/")
        return p.with_suffix(".py").exists() or (p / "__init__.py").exists()

    @staticmethod
    def param_names(n: ast.FunctionDef) -> list[str]:
        return [x.arg for x in n.args.posonlyargs + n.args.args]

    def defaults(self, f: str) -> dict[int, object]:
        n = self.functions[f]
        pos = n.args.posonlyargs + n.args.args
        start = len(pos) - len(n.args.defaults)
        out = {}
        for i, d in enumerate(n.args.defaults):
            try:
                out[start + i] = ast.literal_eval(d)
            except Exception:
                out[start + i] = MISSING
        return out

    # -- types: seeds ------------------------------------------------------- #

    def note_param(self, f, i, t, src, force=False):
        if t is None or t == ANY:
            return
        k = (f, i)
        if force or k not in self.ptype:
            self.ptype[k], self.psrc[k] = t, src
        elif self.ptype[k] != t:
            self.ptype[k], self.psrc[k] = join([self.ptype[k], t]) or ANY, self.psrc[k] + " + " + src

    def note_ret(self, f, t, src):
        if t is None:
            self.runknown.add(f)
            return
        self.rcand[f].append((t, src))

    def load_vectors(self, vectors):
        self.vectors = vectors
        if not vectors:
            return
        for v in vectors.get("vectors", []):
            f = v.get("fn")
            self.nvec[f] = self.nvec.get(f, 0) + 1
            for i, a in enumerate(v.get("args", [])):
                self.note_param(f, i, vec_type(a), "recorded call")
            leg = v.get("legacy") or {}
            if "result" in leg:
                self.note_ret(f, vec_type(leg["result"]), "recorded call")
            err = leg.get("error") or leg.get("raises")
            if err:
                name = (err.get("type") or err.get("name") or err.get("class")) if isinstance(err, dict) else err
                if isinstance(name, str):
                    self.errs.setdefault(f, set()).add(name.split(".")[-1])

    def seeds(self):
        for f, n in self.functions.items():
            if n.args.vararg or n.args.kwarg or n.args.kwonlyargs:
                self.variadic.add(f)
            for i, a in enumerate(n.args.posonlyargs + n.args.args):
                if isinstance(a.annotation, ast.Name) and a.annotation.id in PY_NAMES:
                    self.note_param(f, i, (a.annotation.id, None), "annotation", force=True)
            for i, v in self.defaults(f).items():
                if v is not MISSING:
                    self.note_param(f, i, lit_ty(v), "default value")
            if isinstance(n.returns, ast.Name) and n.returns.id in PY_NAMES + ("None",):
                self.note_ret(f, ("none" if n.returns.id == "None" else n.returns.id, None), "annotation")

    # -- tests: call sites and patches -------------------------------------- #

    def import_aliases(self, tree):
        aliases, direct = set(), set()
        for n in ast.walk(tree):
            if isinstance(n, ast.Import):
                for a in n.names:
                    if a.name == self.name:
                        aliases.add(a.asname or a.name.split(".")[-1])
            elif isinstance(n, ast.ImportFrom) and n.module == self.name:
                for a in n.names:
                    direct.add(a.asname or a.name)
        return aliases, direct

    def module_fn(self, func, aliases, direct):
        if isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name) and func.value.id in aliases:
            return func.attr
        if isinstance(func, ast.Name) and func.id in direct:
            return func.id
        return None

    def scan_tests(self):
        for p in sorted(self.root.glob("test/**/test_*.py")):
            rel = p.relative_to(self.root).as_posix()
            try:
                tree = ast.parse(p.read_text(encoding="utf-8"), filename=str(p))
            except SyntaxError:
                continue
            aliases, direct = self.import_aliases(tree)
            if not aliases and not direct:
                continue
            self.test_files.append(rel)
            for cls in [c for c in tree.body if isinstance(c, ast.ClassDef) and is_test_case(c)]:
                fixture = {m.name: m.lineno for m in cls.body
                           if isinstance(m, ast.FunctionDef) and m.name in ("setUp", "tearDown")}
                for m in cls.body:
                    if isinstance(m, ast.FunctionDef) and m.name.startswith("test"):
                        self.read_test(rel, m, f"{cls.name}.{m.name}", aliases, direct, fixture)
            for m in tree.body:
                if isinstance(m, ast.FunctionDef) and m.name.startswith("test"):
                    self.read_test(rel, m, m.name, aliases, direct, {})

    def read_test(self, rel, m, node, aliases, direct, fixture):
        info = {"name": m.name.rsplit(".", 1)[-1], "node": node, "file": rel, "line": m.lineno,
                "end": m.end_lineno, "asserts": 0, "calls": [], "patches": [], "fixture": fixture,
                "skip": any(base_name(d) == "skip" for d in m.decorator_list)}
        loops = {}
        for n in ast.walk(m):
            if isinstance(n, ast.For) and isinstance(n.iter, (ast.Tuple, ast.List)) and n.iter.elts:
                t = join([lit_ty(e.value) for e in n.iter.elts if isinstance(e, ast.Constant)])
                if t:
                    for tgt in ast.walk(n.target):
                        if isinstance(tgt, ast.Name):
                            loops[tgt.id] = t
        for n in ast.walk(m):
            if isinstance(n, ast.Call):
                if isinstance(n.func, ast.Attribute) and (n.func.attr.startswith("assert") or n.func.attr == "fail"):
                    info["asserts"] += 1
                g = self.module_fn(n.func, aliases, direct)
                if g in self.functions:
                    if g not in info["calls"]:
                        info["calls"].append(g)
                    for i, a in enumerate(n.args):
                        t = lit_ty(a.value) if isinstance(a, ast.Constant) else loops.get(a.id) if isinstance(a, ast.Name) else None
                        self.note_param(g, i, t, f"test call site {rel}:{n.lineno}")
            elif isinstance(n, ast.Assert):
                info["asserts"] += 1
            elif isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Attribute):
                g = self.module_fn(n.targets[0], aliases, direct)
                if g in self.functions:
                    info["patches"].append(g)
                    if isinstance(n.value, ast.Lambda):
                        ctx = f"patch {rel}:{n.lineno}"
                        self.sig[ctx] = [a.arg for a in n.value.args.args]
                        body = n.value.body if isinstance(n.value.body, list) else [ast.Return(value=n.value.body)]
                        for r in body:
                            if isinstance(r, ast.Return):
                                self.arith_binds(r, ctx)
                                self.note_ret(g, self.expr(r.value, ctx) if r.value else ("none", None),
                                              f"test patch {rel}:{n.lineno}")
                        for i, name in enumerate(self.sig[ctx]):
                            if (ctx, i) in self.ptype:
                                self.note_param(g, i, self.ptype[(ctx, i)], "test patch parameter")
        self.tests.append(info)

    # -- types: what the body does with a name ------------------------------ #

    def expr(self, n, f):
        if isinstance(n, ast.Constant):
            return lit_ty(n.value)
        if isinstance(n, ast.Name):
            if f in self.sig and n.id in self.sig[f]:
                return self.ptype.get((f, self.sig[f].index(n.id)))
            if (f, n.id) in self.ltype:
                return self.ltype[(f, n.id)]
            if f in self.functions and n.id in self.consts:
                return self.consts[n.id][1]
            return None
        if isinstance(n, ast.BinOp):
            l, r = self.expr(n.left, f), self.expr(n.right, f)
            if isinstance(n.op, ast.Mult) and (l and l[0] == "bytes" or r and r[0] == "bytes"):
                return ("bytes", None)
            if l is None or r is None:
                return None
            if l[0] == "str" and r[0] == "str" and isinstance(n.op, ast.Add):
                return ("str", None)
            if {l[0], r[0]} <= {"int", "intneg"}:
                return ("intneg" if "intneg" in (l[0], r[0]) else "int", None)
            return None
        if isinstance(n, (ast.Compare, ast.BoolOp)):
            return ("bool", None)
        if isinstance(n, ast.UnaryOp):
            if isinstance(n.op, ast.Not):
                return ("bool", None)
            t = self.expr(n.operand, f)
            return ("intneg", None) if t and t[0] in ("int", "intneg") else t
        if isinstance(n, ast.Subscript):
            b = self.expr(n.value, f)
            if b is None:
                return None
            if isinstance(n.slice, ast.Slice):
                return b
            return {"bytes": ("int", None), "str": ("str", None), "list": b[1], "dict": b[1][1] if b[1] else None}.get(b[0])
        if isinstance(n, ast.Call):
            fn = n.func
            if isinstance(fn, ast.Name):
                if fn.id == "len":
                    return ("int", None)
                if fn.id == "bytearray":
                    return ("bytes", None)
                if fn.id in PY_NAMES:
                    return (fn.id, None)
                if fn.id in self.functions:
                    return join([t for t, _ in self.rcand[fn.id]])
                if fn.id in self.classes:
                    return ("obj", fn.id)
            return None
        if isinstance(n, ast.IfExp):
            return join([self.expr(n.body, f), self.expr(n.orelse, f)])
        return None

    def bind(self, f, name, t, src):
        if t is None or t == ANY:
            return
        if name in self.sig.get(f, ()):
            self.note_param(f, self.sig[f].index(name), t, src)
        else:
            k = (f, name)
            if k not in self.ltype:
                self.ltype[k] = t
            elif self.ltype[k] != t:
                self.ltype[k] = join([self.ltype[k], t]) or ANY

    def arith_binds(self, node, f):
        """`bytes * x` and `range(x)`: x is an int, whatever else is known about it."""
        for x in ast.walk(node):
            if isinstance(x, ast.BinOp) and isinstance(x.op, ast.Mult):
                l, r = self.expr(x.left, f), self.expr(x.right, f)
                if l and l[0] == "bytes" and r is None and isinstance(x.right, ast.Name):
                    self.bind(f, x.right.id, ("int", None), "multiplied with bytes")
                if r and r[0] == "bytes" and l is None and isinstance(x.left, ast.Name):
                    self.bind(f, x.left.id, ("int", None), "multiplied with bytes")
            elif isinstance(x, ast.Call) and isinstance(x.func, ast.Name) and x.func.id == "range" \
                    and x.args and isinstance(x.args[0], ast.Name) and self.expr(x.args[0], f) is None:
                self.bind(f, x.args[0].id, ("int", None), "argument of range()")

    def module_fn_local(self, func):
        if isinstance(func, ast.Name) and (func.id in self.functions or func.id in self.classes):
            return func.id
        return None

    def infer(self):
        self.seeds()
        for f, n in self.functions.items():
            for st in ast.walk(n):
                if isinstance(st, ast.Global):
                    self.gdeclared.setdefault(f, set()).update(st.names)
        assign_target = {}   # id(call) -> (function, name or None): `x = g(...)` or `return g(...)`
        for _ in range(25):
            before = self.fingerprint()
            for f, n in self.functions.items():
                names = self.sig[f]
                for st in ast.walk(n):
                    if isinstance(st, ast.With):
                        self.io.add(f)
                    if isinstance(st, ast.Call):
                        g = self.module_fn_local(st.func)
                        if g:
                            if g not in self.calls.setdefault(f, []):
                                self.calls[f].append(g)
                            if g in self.functions:
                                for i, a in enumerate(st.args):
                                    if not isinstance(a, ast.Name):
                                        continue
                                    pt, at = self.ptype.get((g, i)), self.expr(a, f)
                                    if pt and pt != ANY:          # a typed parameter types its argument
                                        self.bind(f, a.id, pt, f"call site in {f}")
                                    elif at and at != ANY and (g, i) not in self.ptype:
                                        self.note_param(g, i, at, f"call site in {f}")   # and a typed argument its parameter
                        elif base_name(getattr(st.func, "attr", None) or getattr(st.func, "id", "")) in ("urandom",) \
                                or (isinstance(st.func, ast.Name) and st.func.id == "open"):
                            self.io.add(f)
                    if isinstance(st, ast.Assign) and len(st.targets) == 1 and isinstance(st.targets[0], ast.Name):
                        name = st.targets[0].id
                        if name in self.gdeclared.get(f, ()):
                            self.gwrites.setdefault(f, set()).add(name)
                        else:
                            t = self.expr(st.value, f)
                            if t:
                                self.bind(f, name, t, f"assigned in {f}")
                            elif isinstance(st.value, ast.Call):
                                assign_target[id(st.value)] = (f, name)
                    if isinstance(st, ast.AnnAssign) and isinstance(st.target, ast.Name) \
                            and isinstance(st.annotation, ast.Name) and st.annotation.id in PY_NAMES:
                        self.bind(f, st.target.id, (st.annotation.id, None), "annotation")
                    if isinstance(st, ast.AugAssign) and isinstance(st.target, ast.Name) and st.target.id in names:
                        self.mutable.add((f, names.index(st.target.id)))
                    if isinstance(st, ast.Return) and f in self.functions:
                        if st.value is None:
                            self.rcand[f].append((("none", None), "bare return"))
                        else:
                            t = self.expr(st.value, f)
                            if t:
                                self.rcand[f].append((t, f"return in {f}"))
                            else:
                                self.runknown.add(f)
                                if isinstance(st.value, ast.Call):
                                    assign_target[id(st.value)] = (f, None)
                    if isinstance(st, ast.Raise) and st.exc is not None:
                        e = st.exc.func if isinstance(st.exc, ast.Call) else st.exc
                        if isinstance(e, ast.Name) and e.id in self.classes:
                            self.errs.setdefault(f, set()).add(e.id)
                self.arith_binds(n, f)
            # backward: a call to a module function whose result lands where a type is already known
            for f, n in self.functions.items():
                for st in ast.walk(n):
                    if isinstance(st, ast.Call) and id(st) in assign_target:
                        g = self.module_fn_local(st.func)
                        cf, name = assign_target[id(st)]
                        if g in self.functions and not self.rcand[g] and g not in self.runknown:
                            t = self.ltype.get((cf, name)) if name else join([x for x, _ in self.rcand[cf]])
                            if t and t != ANY:
                                self.rcand[g].append((t, f"result used in {cf}"))
            if self.fingerprint() == before:
                break
        self.rtype = {f: join([t for t, _ in c]) for f, c in self.rcand.items()}
        for f, n in self.functions.items():   # no `return <value>` anywhere: the function returns nothing
            if not any(isinstance(x, ast.Return) and x.value is not None for x in ast.walk(n)):
                if self.rtype.get(f) is None:
                    self.rtype[f] = ("none", None)
                self.runknown.discard(f)
        changed = True                   # an error travels to a caller that has no `try` of its own
        while changed:
            changed = False
            for f, n in self.functions.items():
                if any(isinstance(x, ast.Try) for x in ast.walk(n)):
                    continue
                for g in self.calls.get(f, []):
                    new = self.errs.get(g, set()) - self.errs.setdefault(f, set())
                    if new:
                        self.errs[f].update(new)
                        changed = True

    def fingerprint(self):
        return json.dumps([sorted((list(k), list(v)) for k, v in self.ptype.items()),
                           sorted((list(k), list(v)) for k, v in self.ltype.items()),
                           self.rcand, sorted(self.runknown)], sort_keys=True, default=str)

    # -- what came out ------------------------------------------------------ #

    def signature(self, f):
        """([(name, Rust type or None, mutable)], return type or None, error class names)."""
        out = [(p, None if f in self.variadic else rust_ty(self.ptype.get((f, i))), (f, i) in self.mutable)
               for i, p in enumerate(self.sig[f])]
        errs = sorted(e for e in self.errs.get(f, ()) if e in self.classes)
        return out, (None if f in self.variadic else rust_ty(self.rtype.get(f), ret=True)), errs

    def complete(self, f):
        params, ret, _ = self.signature(f)
        return ret is not None and all(t is not None for _, t, _ in params)

    def order(self):
        """Callees before callers, from the call graph of the module's own functions."""
        state, out, cycles = {}, [], []

        def visit(f, stack):
            if state.get(f) == 2:
                return
            if state.get(f) == 1:
                cycles.append(" -> ".join(stack + [f]))
                return
            state[f] = 1
            for g in self.calls.get(f, []):
                if g in self.functions and g != f:
                    visit(g, stack + [f])
            state[f] = 2
            out.append(f)
        for f in self.functions:
            visit(f, [])
        return out, cycles

    def counts(self):
        params = sum(len(self.sig[f]) for f in self.functions)
        typed = sum(1 for (f, i), t in self.ptype.items() if f in self.functions and t != ANY)
        return {"functions": len(self.functions), "params": params, "params_typed": typed,
                "signatures_complete": sum(1 for f in self.functions if self.complete(f)),
                "tests": len(self.tests), "classes": len(self.classes),
                "methods": sum(isinstance(m, ast.FunctionDef) for c in self.classes.values() for m in c.body),
                "module_values": len(self.consts)}


# --------------------------------------------------------------------------- #
# emit
# --------------------------------------------------------------------------- #

def render_const(name, value, ty):
    """A Rust `const` for a module-level Python value, or None when it is not rendered."""
    if ty is None or value is None:
        return None
    if ty[0] in ("int", "intneg"):
        widths = ("u8", "u16", "u32", "u64", "u128") if value >= 0 else ("i8", "i16", "i32", "i64", "i128")
        for t in widths:   # the narrowest integer type that holds the value
            bits = int(t[1:])
            lo, hi = (0, 2 ** bits - 1) if t[0] == "u" else (-(2 ** (bits - 1)), 2 ** (bits - 1) - 1)
            if lo <= value <= hi:
                return f"const {rid(name.upper())}: {t} = {value};"
        return None
    if ty[0] == "bool":
        return f"const {rid(name.upper())}: bool = {'true' if value else 'false'};"
    if ty[0] == "float":
        return f"const {rid(name.upper())}: f64 = {value!r};"
    if ty[0] == "str":
        return f"const {rid(name.upper())}: &'static str = {esc_str(value)};"
    if ty[0] == "bytes":
        return f"const {rid(name.upper())}: &'static [u8] = {esc_bytes(value)};"
    return None


def emit(sk: Skeleton, out: Path, deps: list[str], edition: str = "2021", commit: str = "") -> dict:
    sk.infer()
    order, cycles = sk.order()
    uses: set[str] = set()
    lines: list[str] = []
    holes: list[tuple] = []
    untyped: list[dict] = []

    header = [f"//! Skeleton of `{sk.rel}` of the legacy firmware{f' at {commit}' if commit else ''}, made by",
              "//! tools/research/skeleton_rs.py before any model was called. Everything outside a",
              "//! `hole` is mechanical: fill each hole, then delete its marker and the `allow` lines."]
    if sk.doc:
        header.insert(0, "//! " + sk.doc.splitlines()[0].strip())
    sib = sorted({m for m, _, s in sk.imports if s})
    ext = sorted({m for m, _, s in sk.imports if not s})
    if sib:
        header.append("//! Firmware modules this one imports (port them first): "
                      + ", ".join(f"`{m}`" for m in sib) + ".")
    if ext:
        header.append("//! Other imports, each to be replaced by a crate or a hole: " + ", ".join(f"`{m}`" for m in ext) + ".")
    header.append("//! Fill order, callees before callers: " + ", ".join(f"`{f}`" for f in order)
                  + (f". Cycles: {'; '.join(cycles)}." if cycles else ". No cycle."))
    lines += header + [""]

    # module-level values
    for name in sk.const_order:
        value, ty, lineno = sk.consts[name]
        upper = rid(name.upper())
        vis = "" if name.startswith("_") else "pub "
        writers = sorted(f for f, w in sk.gwrites.items() if name in w)
        if ty and ty[0] == "bytes" and isinstance(value, (bytes, bytearray)) and writers:
            uses.add("std::sync::Mutex")
            init = f"[0x{value[0]:02x}; {len(value)}]" if len(set(value)) == 1 \
                else "[" + ", ".join(f"0x{x:02x}" for x in value) + "]"
            lines += [f"/// Source: {sk.rel}:{lineno}. Reassigned under `global` by {', '.join(writers)}, so it is a locked static.",
                      f"{vis}static {upper}: Mutex<[u8; {len(value)}]> = Mutex::new({init});", ""]
            continue
        r = render_const(name, value, ty)
        if r:
            lines.append(f"/// Source: {sk.rel}:{lineno}.")
            if name.startswith("_"):
                lines.append("#[allow(dead_code)]")
            lines += [vis + r, ""]
        else:
            lines += [f"// Hole c{len([h for h in holes if h[0] == 'module value']) + 1} (module value): `{name}` at "
                      f"{sk.rel}:{lineno} is not a literal value the generator can type; declare it here.", ""]
            holes.append(("module value", name, f"{sk.rel}:{lineno}"))

    # classes
    kh = 0
    for cname, c in sk.classes.items():
        bases = [base_name(b) for b in c.bases] or ["object"]
        outside = [b for b in bases if b not in sk.classes and b != "object"]
        exc = any("Error" in b or "Exception" in b for b in bases) or cname.endswith(("Error", "Exception"))
        doc = (ast.get_docstring(c) or "").strip().splitlines()
        head = [f"/// Source: {sk.rel}:{c.lineno}-{c.end_lineno}, `class {cname}({', '.join(bases)})`."]
        if doc:
            head.insert(0, "/// " + doc[0].strip())
        if outside:
            kh += 1
            head.append(f"/// Hole k{kh} (base type): the base `{outside[0]}` is not in this module. Port it first and "
                        f"make `{cname}` one of its error cases.")
            holes.append(("base type", cname, f"{sk.rel}:{c.lineno}"))
        lines += head + ["#[derive(Debug)]", f"pub struct {rid(cname)};"]
        attrs = [(t.targets[0].id, t.value.value) for t in c.body if isinstance(t, ast.Assign)
                 and len(t.targets) == 1 and isinstance(t.targets[0], ast.Name) and isinstance(t.value, ast.Constant)]
        methods = [m.name for m in c.body if isinstance(m, ast.FunctionDef)]
        if attrs or methods:
            lines.append(f"impl {rid(cname)} {{")
            for n_, v_ in attrs:
                t = lit_ty(v_)
                if t and t[0] == "str":
                    lines += [f"    /// Source: the class attribute `{n_}`.", f"    pub const {rid(n_.upper())}: &'static str = {esc_str(v_)};"]
                elif t and t[0] in ("int", "bool"):
                    lines += [f"    /// Source: the class attribute `{n_}`.", f"    pub const {rid(n_.upper())}: {rust_ty(t)} = {json.dumps(v_)};"]
                else:
                    lines.append(f"    // Hole: the class attribute `{n_}` has a type the generator does not render.")
            if methods:
                kh += 1
                lines.append(f"    // Hole k{kh} (methods): {', '.join('`' + m + '`' for m in methods)}.")
                holes.append(("methods", cname, f"{sk.rel}:{c.lineno}"))
            lines.append("}")
        lines.append("")

    # functions
    h = 0
    sig_rows = []
    for f, n in sk.functions.items():
        params, ret, errs = sk.signature(f)
        doc = (ast.get_docstring(n) or "").strip().splitlines()
        called = [g for g in sk.calls.get(f, []) if g in sk.functions]
        note = [x.strip() for x in doc[:1]] + [f"Source: {sk.rel}:{n.lineno}-{n.end_lineno}."]
        if called:
            note.append("Calls " + ", ".join(f"`{g}`" for g in called) + ".")
        if sk.gwrites.get(f):
            note.append("Reassigns module state " + ", ".join(f"`{g}`" for g in sorted(sk.gwrites[f])) + ".")
        if f in sk.io:
            note.append("Reaches outside the module (a file, a device).")
        nvec = sk.nvec.get(f, 0)
        note.append(f"Hole h{h + 1} (body): {nvec} recorded call(s) are replayed through this function"
                    + ("" if nvec else "; the tests reach it through module state only") + ".")
        lines += [f"/// {x}" for x in note]
        h += 1
        sig_rows.append({"fn": f, "line": n.lineno,
                         "params": [{"name": p, "type": t, "mutable": m, "from": sk.psrc.get((f, i), "")}
                                    for i, (p, t, m) in enumerate(params)],
                         "ret": ret, "ret_partial": f in sk.runknown, "errors": errs,
                         "recorded_calls": nvec, "calls": called})
        missing = [p for (p, t, _), i in zip(params, range(len(params))) if t is None] + (["<return>"] if ret is None else [])
        if not missing:
            need = [ret] + [t for _, t, _ in params]
            uses.update(u for u in ("std::collections::HashMap", "std::collections::HashSet")
                        if any(t and u.rsplit("::", 1)[-1] in t for t in need))
            ps = ", ".join(f"{'mut ' if m else ''}{rid(p)}: {t}" for p, t, m in params)
            r = f"Result<{ret}, {errs[0]}>" if len(errs) == 1 else (f"Result<{ret}, ({' | '.join(errs)})>" if errs else ret)
            if f.startswith("_"):
                lines.append("#[allow(dead_code)]")
            lines.append("#[allow(unused_variables" + (", unused_mut" if any(m for _, _, m in params) else "") + ")]")
            lines += [f"{'pub ' if not f.startswith('_') else ''}fn {rid(f)}({ps}) -> {r} {{",
                      f'    todo!("hole h{h}: the body of `{f}` ({sk.rel}:{n.lineno}-{n.end_lineno})")', "}", ""]
        else:
            py = ast.unparse(n.args)
            shown = ", ".join(f"{p}: /* hole */" if t is None else f"{p}: {t}" for p, t, _ in params)
            lines += [f"// Hole h{h} (signature and body): no type for {', '.join('`' + m + '`' for m in missing)}.",
                      f"// Python: `def {f}({py})`. Write the fn, then the body.",
                      f"// fn {rid(f)}({shown}) -> {ret or '/* hole */'};", ""]
            untyped.append({"fn": f, "missing": missing})

    # tests
    lines += ["#[cfg(test)]", "mod tests {", "    #[allow(unused_imports)]", "    use super::*;", ""]
    fixtures = sorted({(t["file"], t["node"].rsplit(".", 1)[0]) for t in sk.tests if t["fixture"]})
    for rel, cls in fixtures:
        lines.append(f"    // Source: {rel}, class `{cls}`: setUp and tearDown swap module state around each test. "
                     f"The port needs a guard that restores it.")
    if fixtures:
        lines.append("")
    for t, info in enumerate(sk.tests, 1):
        short = info["name"]
        extra = (". Calls " + ", ".join(f"`{c}`" for c in info["calls"]) if info["calls"] else "") + \
                (". Patches " + ", ".join(f"`{c}`" for c in info["patches"]) if info["patches"] else "")
        lines.append(f"    /// Source: {info['file']}:{info['line']}-{info['end']}, {info['asserts']} assertion(s){extra}.")
        if info["skip"]:
            lines.append("    #[ignore]")
        lines += ["    #[test]", f"    fn {rid(short)}() {{",
                  f'        todo!("hole t{t}: port the body of `{short}` ({info["file"]}:{info["line"]})")', "    }", ""]
    lines += ["}", ""]

    text = "\n".join(lines).rstrip("\n") + "\n"
    if uses:
        head, _, rest = text.partition("\n\n")
        text = head + "\n\n" + "".join(f"use {u};\n" for u in sorted(uses)) + "\n" + rest

    (out / "src").mkdir(parents=True, exist_ok=True)
    (out / "src" / "lib.rs").write_text(text, encoding="utf-8")
    toml = ["[package]", 'name = "rw_skeleton"', 'version = "0.0.0"', f'edition = "{edition}"', "",
            "[lib]", 'path = "src/lib.rs"', ""]
    if deps:
        toml += ["[dependencies]", *deps, ""]
    (out / "Cargo.toml").write_text("\n".join(toml), encoding="utf-8")

    model = {"module": sk.rel, "legacy_commit": commit, "test_files": sk.test_files,
             "counts": dict(sk.counts(), holes=len(holes) + h + len(sk.tests), untyped_signatures=untyped),
             "fill_order": order, "cycles": cycles, "functions": sig_rows,
             "items_outside_functions": holes,
             "imports": {"firmware": sib, "other": ext},
             "tests": [{k: t[k] for k in ("name", "node", "file", "line", "asserts", "calls", "patches", "skip")}
                       for t in sk.tests]}
    (out / "skeleton.json").write_text(json.dumps(model, indent=1) + "\n", encoding="utf-8")
    return model


# --------------------------------------------------------------------------- #
# measure
# --------------------------------------------------------------------------- #

TOK = re.compile(r"""
    (?P<ws>\s+)
  | (?P<comment>//[^\n]*|/\*.*?\*/)
  | (?P<str>b?"(?:\\.|[^"\\])*")
  | (?P<char>b?'(?:\\.|[^'\\])')
  | (?P<num>0x[0-9a-fA-F_]+(?:_?[a-zA-Z]{1,4}\b)?|\d[\d_]*(?:\.\d[\d_]*)?(?:[eE][+-]?\d+)?(?:_?[a-zA-Z]{1,4}\b)?)
  | (?P<ident>[A-Za-z_][A-Za-z0-9_]*)
  | (?P<op>->|::|=>|==|!=|<=|>=|&&|\|\||<<|>>|\.\.=|\.\.|[^\sA-Za-z0-9_])
""", re.S | re.X)


def tokens(text: str) -> list[str]:
    out, i = [], 0
    while i < len(text):
        m = TOK.match(text, i)
        if not m:
            i += 1
            continue
        i = m.end()
        if m.lastgroup not in ("ws", "comment"):
            out.append(m.group())
    return out


def lcs(a, b) -> int:
    prev = [0] * (len(b) + 1)
    for x in a:
        cur = [0]
        app = cur.append
        for j, y in enumerate(b):
            app(prev[j] + 1 if x == y else (prev[j + 1] if prev[j + 1] >= cur[j] else cur[j]))
        prev = cur
    return prev[-1]


def split_tests(text: str):
    i = text.find("#[cfg(test)]")
    return (text, "") if i < 0 else (text[:i], text[i:])


def lines_of(text: str, doc: bool) -> list[str]:
    out = []
    for ln in text.splitlines():
        s = " ".join(ln.split())
        if not s:
            continue
        if (s.startswith("///") or s.startswith("//!")) != doc or (not doc and s.startswith("//")):
            continue
        out.append(s)
    return out


def items(c: contracts_rs.RustContract) -> dict:
    n = contracts_rs._norm
    return {"functions": {n(f.name) for f in c.fns if not f.is_test and not f.in_tests and not f.is_method},
            "tests": {n(x) for x in c.tests},
            "module values": {n(name) for name, _ in c.consts},
            "types": {n(name) for _, name in c.types}}


def param_types(params: str) -> list[str]:
    out = []
    for p in contracts_rs.split_top_level(params, ","):
        p = p.strip()
        if ":" in p:
            out.append(" ".join(p.split(":", 1)[1].split()).replace("mut ", ""))
    return out


def measure(skeleton: Path, final: Path) -> dict:
    res: dict = {}
    s_text, f_text = skeleton.read_text(encoding="utf-8"), final.read_text(encoding="utf-8")
    res["skeleton_lines"], res["final_lines"] = len(s_text.splitlines()), len(f_text.splitlines())
    tok = {}
    s_code, s_test = split_tests(s_text)
    f_code, f_test = split_tests(f_text)
    for name, a, b in (("whole file", s_text, f_text), ("without the tests", s_code, f_code),
                       ("the tests", s_test, f_test)):
        ta, tb = tokens(a), tokens(b)
        common = lcs(ta, tb) if ta and tb else 0
        tok[name] = {"skeleton": len(ta), "final": len(tb), "common": common,
                     "share_of_final": round(common / max(1, len(tb)), 4)}
    res["tokens"] = tok
    s_lines, f_lines = lines_of(s_text, False), lines_of(f_text, False)
    s_doc, f_doc = lines_of(s_text, True), lines_of(f_text, True)
    res["lines"] = {"final_code": len(f_lines), "final_code_in_skeleton": sum(1 for x in f_lines if x in set(s_lines)),
                    "final_doc": len(f_doc), "final_doc_in_skeleton": sum(1 for x in f_doc if x in set(s_doc)),
                    "final_total": res["final_lines"], "skeleton_total": res["skeleton_lines"]}
    sc, fc = contracts_rs.parse_rust(s_text, str(skeleton)), contracts_rs.parse_rust(f_text, str(final))
    si, fi = items(sc), items(fc)
    res["items"] = {k: {"final": len(v), "in_skeleton": len(v & si[k]), "missing_from_skeleton": sorted(v - si[k]),
                        "only_in_skeleton": sorted(si[k] - v)} for k, v in fi.items()}
    tot = sum(v["final"] for v in res["items"].values())
    hit = sum(v["in_skeleton"] for v in res["items"].values())
    res["items"]["total"] = {"final": tot, "in_skeleton": hit, "share_of_final": round(hit / max(1, tot), 4)}
    n = contracts_rs._norm
    sf = {n(f.name): f for f in sc.fns if not f.is_test and not f.in_tests and not f.is_method}
    ff = {n(f.name): f for f in fc.fns if not f.is_test and not f.in_tests and not f.is_method}
    rows = []
    for k, f in sf.items():
        g = ff.get(k)
        if g is None:
            rows.append({"fn": f.name, "in_final": False})
            continue
        sp, fp = param_types(f.params), param_types(g.params)
        sret, fret = f.ret.strip() or "()", g.ret.strip() or "()"
        rows.append({"fn": f.name, "in_final": True, "params": len(sp),
                     "param_types_equal": sp == fp, "param_families_equal": [family(x) for x in sp] == [family(x) for x in fp],
                     "return_equal": sret == fret, "return_families_equal": family(sret) == family(fret),
                     "skeleton": f"({f.params}) -> {sret}", "final": f"({g.params}) -> {fret}"})
    res["signatures"] = {
        "rows": rows,
        "functions_in_both": sum(1 for r in rows if r["in_final"]),
        "agree_exact": sum(1 for r in rows if r.get("in_final") and r["param_types_equal"] and r["return_equal"]),
        "agree_by_family": sum(1 for r in rows if r.get("in_final") and r["param_families_equal"] and r["return_families_equal"])}
    return res


# --------------------------------------------------------------------------- #
# survey
# --------------------------------------------------------------------------- #

def survey(root: Path, modules: list[str], vectors_dir: Path | None) -> dict:
    rows = []
    for rel in modules:
        vectors = None
        if vectors_dir:
            p = vectors_dir / (rel.replace("/", "__") + ".json")
            if p.exists():
                vectors = json.loads(p.read_text(encoding="utf-8"))
        try:
            sk = Skeleton(root, rel, vectors)
            sk.infer()
            row = dict(sk.counts(), module=rel, vectors=sum(sk.nvec.values()),
                       untyped=[f for f in sk.functions if not sk.complete(f)],
                       return_partly_unknown=sorted(sk.runknown))
        except Exception as e:  # reported, never hidden: a module the generator cannot read is a result too
            row = {"module": rel, "error": f"{type(e).__name__}: {e}"}
        rows.append(row)
    return {"modules": rows}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("emit")
    e.add_argument("--root", required=True, type=Path)
    e.add_argument("--module", required=True)
    e.add_argument("--vectors", type=Path)
    e.add_argument("--deps", action="append", default=[])
    e.add_argument("--edition", default="2021")
    e.add_argument("--commit", default="")
    e.add_argument("--out", required=True, type=Path)
    m = sub.add_parser("measure")
    m.add_argument("--skeleton", required=True, type=Path)
    m.add_argument("--final", required=True, type=Path)
    m.add_argument("--json", type=Path)
    s = sub.add_parser("survey")
    s.add_argument("--root", required=True, type=Path)
    s.add_argument("--modules", nargs="+", required=True)
    s.add_argument("--vectors-dir", type=Path)
    s.add_argument("--json", type=Path)
    a = ap.parse_args(argv)

    if a.cmd == "emit":
        vec = json.loads(a.vectors.read_text(encoding="utf-8")) if a.vectors else None
        model = emit(Skeleton(a.root, a.module, vec), a.out, a.deps, a.edition, a.commit)
        print(json.dumps({"out": str(a.out), **model["counts"], "fill_order": model["fill_order"], "functions": [
            {"fn": r["fn"], "params": [(p["name"], p["type"], p["from"]) for p in r["params"]], "ret": r["ret"],
             "ret_partial": r["ret_partial"], "errors": r["errors"], "recorded_calls": r["recorded_calls"]}
            for r in model["functions"]]}, indent=1))
        return 0
    if a.cmd == "measure":
        res = measure(a.skeleton, a.final)
        if a.json:
            a.json.write_text(json.dumps(res, indent=1) + "\n", encoding="utf-8")
        show = {"tokens": res["tokens"], "lines": res["lines"],
                "items": dict(res["items"]["total"],
                              missing={k: v["missing_from_skeleton"] for k, v in res["items"].items() if k != "total"}),
                "signatures": dict({k: v for k, v in res["signatures"].items() if k != "rows"},
                                   rows=[{k: r.get(k) for k in ("fn", "in_final", "param_types_equal", "return_equal")}
                                         for r in res["signatures"]["rows"]])}
        print(json.dumps(show, indent=1))
        return 0
    res = survey(a.root, a.modules, a.vectors_dir)
    if a.json:
        a.json.write_text(json.dumps(res, indent=1) + "\n", encoding="utf-8")
    print(f"{'module':30} {'fns':>4} {'methods':>7} {'params':>6} {'typed':>6} {'complete':>8} {'tests':>5} {'vectors':>7}  untyped")
    for r in res["modules"]:
        if "error" in r:
            print(f"{r['module']:30} ERROR {r['error']}")
            continue
        print(f"{r['module']:30} {r['functions']:>4} {r['methods']:>7} {r['params']:>6} {r['params_typed']:>6} {r['signatures_complete']:>8} "
              f"{r['tests']:>5} {r['vectors']:>7}  {', '.join(r['untyped']) or '-'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
