"""The Python source of an upstream wallet, read once: its modules, its symbols with fingerprints,
its string literals, and what each function calls. Nothing here is imported or run from the
upstream; the AST is read, as ``tools/extract_inventory.py`` reads the Specter-DIY tree.

One definition of a fingerprint for the whole tree: ``extract_inventory.fingerprint`` (the sha256
of a symbol's source text, cut to 16 hex) and ``extract_inventory.digest`` (the same for a file).
A catalogue of another wallet is diffed against a former one by these.
"""
from __future__ import annotations

import ast
import fnmatch
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

# ``tools/extract_inventory.py`` is loaded by its file, not by name: putting ``tools/`` on
# sys.path would put the tree's own ``tools/coverage.py`` in front of the standard library's
import importlib.util  # noqa: E402

_spec = importlib.util.spec_from_file_location("extract_inventory", ROOT / "tools" / "extract_inventory.py")
legacy = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(legacy)   # fingerprint and digest: one definition for the tree

from catalogue import sym_id  # noqa: E402

UNRESOLVED = object()
TRANSLATORS = ("t", "_", "tr", "translate")   # the calls a label is wrapped in, per wallet


class Module:
    """One source file: its text, its tree, and the nodes its symbols were made from."""

    __slots__ = ("path", "source", "tree", "digest", "lines", "nodes", "error")

    def __init__(self, path: str, source: str, tree: ast.Module | None, error: str | None = None):
        self.path = path
        self.source = source
        self.tree = tree
        self.digest = legacy.digest(source)
        self.lines = source.count("\n") + (0 if source.endswith("\n") else 1)
        self.nodes: dict[str, ast.AST] = {}
        self.error = error


def read_modules(root: Path, sources: str = "src", exclude: list[str] = ()) -> list[Module]:
    """Every ``*.py`` under ``root/sources`` in path order; ``exclude`` globs are skipped by relative path."""
    base = Path(root) / sources
    out = []
    for f in sorted(base.rglob("*.py")):
        rel = f.relative_to(root).as_posix()
        if "__pycache__" in rel or any(fnmatch.fnmatch(rel, g) for g in exclude):
            continue
        try:
            source = f.read_text(encoding="utf-8")
            tree = ast.parse(source)
        except (SyntaxError, UnicodeDecodeError, ValueError) as e:  # MicroPython is not always CPython's grammar
            out.append(Module(rel, "", None, f"{type(e).__name__}: {e}"))
            continue
        out.append(Module(rel, source, tree))
    return out


def _args(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> list[str]:
    return legacy.args_of(fn)


def _calls_in(node: ast.AST) -> list[str]:
    """The names of what ``node`` calls: a class it instantiates, a function it calls."""
    names = []
    for sub in ast.walk(node):
        if isinstance(sub, ast.Call):
            f = sub.func
            if isinstance(f, ast.Name):
                names.append(f.id)
            elif isinstance(f, ast.Attribute):
                names.append(f.attr)
    return names


def symbol_record(mod: Module, node, qualname: str, kind: str) -> dict:
    while any(r["qualname"] == qualname for r in mod.nodes.get("__records__", [])):
        qualname = qualname.split("~")[0] + f"~{int(qualname.split("~")[1]) + 1 if '~' in qualname else 2}"
    mod.nodes.setdefault("__records__", []).append({"qualname": qualname})
    rec = {
        "id": sym_id(mod.path, qualname),
        "kind": kind,
        "path": mod.path,
        "qualname": qualname,
        "line": node.lineno,
        "end": node.end_lineno,
        "fingerprint": legacy.fingerprint(mod.source, node),
        "args": _args(node) if kind != "class" else [],
        "bases": [ast.unparse(b) for b in node.bases] if kind == "class" else [],
        "doc": (ast.get_docstring(node) or "").strip().split("\n")[0][:160],
        "calls": sorted(set(_calls_in(node))),
    }
    mod.nodes[rec["id"]] = node
    return rec


def symbols_of(mod: Module) -> list[dict]:
    """The classes, functions and methods of a module, with the node of each kept on the module."""
    out = []
    if mod.tree is None:
        return out
    for node in mod.tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            out.append(symbol_record(mod, node, node.name, "function"))
        elif isinstance(node, ast.ClassDef):
            out.append(symbol_record(mod, node, node.name, "class"))
            for sub in node.body:
                if isinstance(sub, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    out.append(symbol_record(mod, sub, f"{node.name}.{sub.name}", "method"))
    return out


def by_path(symbols: list[dict]) -> dict[str, list[dict]]:
    """The symbols of each file, for ``enclosing_in``."""
    out: dict[str, list[dict]] = {}
    for s in symbols:
        out.setdefault(s["path"], []).append(s)
    return out


def enclosing_in(bys: list[dict], line: int) -> str | None:
    """The id of the innermost symbol of one file at ``line``: a method or a function over the class
    it is in; among those, the one that starts latest."""
    best = None
    for s in bys:
        if s["line"] <= line <= s["end"]:
            if best is None or (s["kind"] != "class", s["line"]) > (best["kind"] != "class", best["line"]):
                best = s
    return best["id"] if best else None


def parents(tree: ast.AST) -> dict[int, ast.AST]:
    out = {}
    for node in ast.walk(tree):
        for child in ast.iter_child_nodes(node):
            out[id(child)] = node
    return out


def call_name(node: ast.AST) -> str | None:
    """``Menu`` for ``Menu(...)``, ``ctx.display.haha`` -> ``haha`` for a method call."""
    if isinstance(node, ast.Call):
        f = node.func
        if isinstance(f, ast.Name):
            return f.id
        if isinstance(f, ast.Attribute):
            return f.attr
    return None


def keyword_of(node: ast.AST, par: dict[int, ast.AST]) -> str | None:
    """The keyword a node is the value of (``title`` for ``title=...``), else None."""
    p = par.get(id(node))
    if isinstance(p, ast.keyword) and p.arg:
        return p.arg
    return None


def call_context(node: ast.AST, par: dict[int, ast.AST]) -> tuple[str | None, str | None]:
    """The nearest call a node is in and the keyword it is the value of: ``("Menu", "menu")``."""
    kw = keyword_of(node, par)
    cur = par.get(id(node))
    while cur is not None:
        if isinstance(cur, ast.Call):
            return call_name(cur), kw
        cur = par.get(id(cur))
    return None, kw


# --------------------------------------------------------------------- literal resolution
def literal(node: ast.AST | None, scope: dict | None = None, translators: tuple = TRANSLATORS,
            constants: dict | None = None, depth: int = 0) -> object:
    """The value of an expression when it can be read without running it; ``UNRESOLVED`` otherwise.

    Reads a constant, a tuple or a list of resolvable items, a translation call (``t("x")``,
    ``_("x")``) as its argument, a joined string of literals, an addition of resolvable parts, a
    name of the function's scope (``menu_items = [...]``) and a module constant (``X.CONST``).
    """
    if node is None or depth > 6:
        return UNRESOLVED
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, (ast.Tuple, ast.List, ast.Set)):
        items = [literal(e, scope, translators, constants, depth + 1) for e in node.elts]
        return UNRESOLVED if any(i is UNRESOLVED for i in items) else (tuple(items) if isinstance(node, ast.Tuple) else items)
    if isinstance(node, ast.JoinedStr):
        parts = [literal(v.value if isinstance(v, ast.FormattedValue) else v, scope, translators, constants, depth + 1)
                 for v in node.values]
        return UNRESOLVED if any(p is UNRESOLVED for p in parts) else "".join(str(p) for p in parts)
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        v = literal(node.operand, scope, translators, constants, depth + 1)
        return UNRESOLVED if not isinstance(v, (int, float)) or isinstance(v, bool) else -v
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        a = literal(node.left, scope, translators, constants, depth + 1)
        b = literal(node.right, scope, translators, constants, depth + 1)
        if a is UNRESOLVED or b is UNRESOLVED:
            return UNRESOLVED
        try:
            return a + b
        except TypeError:
            return UNRESOLVED
    if isinstance(node, ast.Call):
        name = call_name(node)
        if name in translators and len(node.args) == 1 and not node.keywords:
            return literal(node.args[0], scope, translators, constants, depth + 1)
        if name == "format" and isinstance(node.func, ast.Attribute):
            return UNRESOLVED
        return UNRESOLVED
    if isinstance(node, ast.Name) and scope is not None and node.id in scope and depth < 6:
        return literal(scope[node.id], scope, translators, constants, depth + 1)
    if isinstance(node, ast.Name) and constants is not None and node.id in constants:
        return constants[node.id]   # a constant of the module, by its name
    if isinstance(node, ast.Attribute) and constants is not None:
        key = ast.unparse(node)
        if key in constants:
            return constants[key]
    return UNRESOLVED


def _preorder(node: ast.AST):
    """The nodes of a tree in source order (a parent before its children, in field order)."""
    yield node
    for field, value in ast.iter_fields(node):
        for kid in (value if isinstance(value, list) else [value]):
            if isinstance(kid, ast.AST):
                yield from _preorder(kid)


def assignments_in(node: ast.AST) -> dict[str, ast.AST]:
    """``name = expr`` and ``name += expr`` of a function's body, in source order, the last
    assignment winning (an addition is the concatenation of what it had and what it adds)."""
    out: dict[str, ast.AST] = {}
    for sub in _preorder(node):
        targets = []
        if isinstance(sub, ast.Assign):
            targets = [t for t in sub.targets if isinstance(t, ast.Name)]
            value = sub.value
        elif isinstance(sub, ast.AnnAssign) and isinstance(sub.target, ast.Name):
            targets, value = [sub.target], sub.value
        elif isinstance(sub, ast.AugAssign) and isinstance(sub.target, ast.Name) and isinstance(sub.op, ast.Add):
            targets, value = [sub.target], ast.BinOp(left=out[sub.target.id] if sub.target.id in out else ast.Constant(None),
                                                     op=ast.Add(), right=sub.value)
        else:
            continue
        for t in targets:
            out[t.id] = value
    return out


def module_constants(tree: ast.AST | None) -> dict:
    """``NAME = <literal>`` and class ``ATTR = <literal>`` of a module, as ``Class.ATTR`` / ``NAME`` keys."""
    out: dict[str, object] = {}
    if tree is None:
        return out
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            v = literal(node.value, None, depth=2)
            if v is not UNRESOLVED:
                out[node.targets[0].id] = v
        elif isinstance(node, ast.ClassDef):
            for sub in node.body:
                targets = []
                if isinstance(sub, ast.Assign):
                    targets = [t.id for t in sub.targets if isinstance(t, ast.Name)]
                elif isinstance(sub, ast.AnnAssign) and isinstance(sub.target, ast.Name):
                    targets = [sub.target.id]
                if targets:
                    v = literal(sub.value, None, depth=2)
                    if v is not UNRESOLVED:
                        for t in targets:
                            out[f"{node.name}.{t}"] = v
                            out[f"{node.name}.{sub.lineno}"] = t
    return out
