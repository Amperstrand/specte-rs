#!/usr/bin/env python3
"""Static inventory of the legacy firmware: every module, class, function and
every GUI call site, extracted from the Python AST.

  python3 tools/extract_inventory.py [--legacy-root DIR] [--out spec/legacy]
  python3 tools/extract_inventory.py --check [--legacy-root DIR] [--out spec/legacy]

Writes:
  inventory.json  modules -> classes/functions (name, line, end, args, doc, a fingerprint
                  of its text) and the GUI calls they make, each once and by line: its kind
                  (`screen`: a screen is opened here; `presenting`: a screen built at another
                  call is presented; `cross-app`: a call into another app), the screen class
                  it opens, and the literal texts it passes by what they are (title, note,
                  message, buttons)
  strings.json    every string literal with file:line and what it is for: `gui` (an
                  argument of a call that opens a screen: a text a user reads, kept whatever
                  its shape), `doc` (a docstring) or `text` (any other of three characters or
                  more that is not an identifier)

`--check` regenerates both from the legacy tree and fails (exit 1) when the
committed files are not what the tree gives: the commit, the counts, every
module and every string are compared. `legacy_root` is where the tree stood on
one machine: it is written, and compared with nothing.

The legacy tree is MicroPython-flavoured Python 3; `ast` parses it as-is. The
root is `SPECTER_LEGACY_ROOT` when the environment names it (the tree the gate
trusts, tools/gate.sh), else the shared clone.
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCREEN_CLASSES = {"Menu", "Alert", "Prompt", "QRAlert", "Progress", "HostSettings", "DevSettings", "InputScreen",
                  "PinScreen", "DerivationScreen", "NumericScreen", "MnemonicScreen", "NewMnemonicScreen",
                  "RecoverMnemonicScreen", "TransactionScreen", "MnemonicPrompt", "ExportMnemonicScreen",
                  "WalletScreen", "XPubScreen", "Bip85MnemonicScreen", "QRWithSD", "ConfirmWalletScreen",
                  "WalletInfoScreen"}
GUI_METHODS = {"menu", "alert", "prompt", "qr_alert", "error", "get_input", "show_screen", "show_progress",
               "devscreen", "show_mnemonic", "new_mnemonic", "recover", "show_loader", "show", "communicate"}
PRESENTING = {"show", "show_screen"}   # present a screen built at another call: not a screen of their own
CROSS_APP = {"communicate"}            # a call into another app (src/app.py): not a screen
ROLE = {"msg": "message"}
BUTTON_ROLES = ("button_text", "confirm_text", "cancel_text")


def literal(node: ast.AST):
    """Return a python constant when the expression is one (f-strings become None).
    A byte string is kept as its text: the apps of the legacy say their prefixes as bytes
    (`prefixes = [b"getrandom"]`, src/app.py)."""
    if isinstance(node, ast.Constant):
        if isinstance(node.value, bytes):
            return node.value.decode("utf-8", "backslashreplace")
        if isinstance(node.value, (str, int, float, bool, type(None))):
            return node.value
    if isinstance(node, (ast.List, ast.Tuple)):
        return [literal(e) for e in node.elts]
    return None


def args_of(node: ast.AST) -> list[str]:
    a = node.args
    out = [x.arg for x in a.posonlyargs + a.args]
    if a.vararg:
        out.append("*" + a.vararg.arg)
    if a.kwarg:
        out.append("**" + a.kwarg.arg)
    return out


def screen_call(sub: ast.AST, own: frozenset[str] = frozenset()) -> str | None:
    """The name a call opens a screen under, or None. A method named like one of the GUI layer
    counts when the GUI is what it is called on (`gui.menu(...)`, `self.gui.alert(...)`,
    `self.manager.gui.prompt(...)`); on `self`, when the class it is in defines no method of
    that name -- the root gives apps and hosts `show_loader` and `communicate`, so
    `self.show_loader(...)` is the GUI's, while `self.menu(...)` in an app is the app's own
    menu, and `self.get_input(...)` in a keystore its own. On anything else
    (`self.manager.menu(...)`, `scr.show_loader(...)`, `w.show(...)`) it is a method of that
    object, and opens nothing here. A screen class is constructed by its name: Menu(...)."""
    if not isinstance(sub, ast.Call):
        return None
    func = sub.func
    if isinstance(func, ast.Name):
        return func.id if func.id in SCREEN_CLASSES else None
    if isinstance(func, ast.Attribute) and func.attr in GUI_METHODS:
        recv = ast.unparse(func.value)
        if recv == "self":
            return None if func.attr in own else func.attr
        if recv == "gui" or recv.endswith(".gui"):
            return func.attr
    return None


def class_defs(parsed: list[tuple[str, ast.AST]]) -> dict[tuple[str, str], frozenset[str]]:
    """For every class of the tree: the names of the methods it defines, its own and those of the
    classes it descends from (a base is given by its name, as the legacy's are)."""
    defined: dict[str, set[tuple[str, str]]] = {}
    methods: dict[tuple[str, str], set[str]] = {}
    bases: dict[tuple[str, str], list[str]] = {}
    for rel, tree in parsed:
        for node in tree.body:
            if isinstance(node, ast.ClassDef):
                k = (rel, node.name)
                defined.setdefault(node.name, set()).add(k)
                methods[k] = {x.name for x in node.body if isinstance(x, (ast.FunctionDef, ast.AsyncFunctionDef))}
                bases[k] = [ast.unparse(b) for b in node.bases]

    def own(k: tuple[str, str], seen: tuple = ()) -> set[str]:
        out = set(methods[k])
        for b in bases[k]:
            for bk in defined.get(b, ()):
                if bk not in seen:
                    out |= own(bk, seen + (k,))
        return out
    return {k: frozenset(own(k)) for k in methods}


def own_of_calls(tree: ast.AST, defs: dict[tuple[str, str], frozenset[str]], path: str) -> dict[int, frozenset[str]]:
    """For each call made in a method of a class of the module: what that class defines.
    A call made elsewhere (a function of the module) is in no class."""
    out: dict[int, frozenset[str]] = {}
    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            own = defs.get((path, node.name), frozenset())
            for sub in node.body:
                if isinstance(sub, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    for call in ast.walk(sub):
                        if isinstance(call, ast.Call):
                            out[id(call)] = own
    return out


def docstring_of(node: ast.AST) -> str | None:
    d = ast.get_docstring(node)
    return " ".join(d.split())[:160] if d else None


def fingerprint(source: str, node: ast.AST) -> str:
    """Sixteen hex digits of the function as the tree has it: its text, from `def` to its
    last line, whitespace and docstring included."""
    text = ast.get_source_segment(source, node) or ""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def digest(source: str) -> str:
    return hashlib.sha256(source.encode("utf-8")).hexdigest()[:16]


def call_kind(name: str) -> str:
    if name in PRESENTING:
        return "presenting"
    if name in CROSS_APP:
        return "cross-app"
    return "screen"


def button_labels(v) -> list[str] | None:
    """The labels of a literal list of button rows: [(value, text, ...), (None, "A SECTION")]."""
    if not isinstance(v, list):
        return None
    labels = []
    for item in v:
        if isinstance(item, list) and len(item) >= 2 and isinstance(item[1], str):
            labels.append(item[1])
        elif isinstance(item, str):
            labels.append(item)
    return labels or None


def texts_of(call: ast.Call, params: list[str] | None) -> dict:
    """The literal texts a call passes, by what they are (title, note, message, buttons): a positional
    argument by the parameter it fills, a keyword by its name. What is not a literal is not here."""
    out: dict = {}
    for i, arg in enumerate(call.args):
        name = params[i] if params and i < len(params) else f"arg{i}"
        v = literal(arg)
        if isinstance(v, str) and len(v) > 1:
            out[ROLE.get(name, name)] = v
        elif name == "buttons":
            labels = button_labels(v)
            if labels:
                out["buttons"] = labels
    for kw in call.keywords:
        if kw.arg is None:
            continue
        v = literal(kw.value)
        if kw.arg == "buttons":
            labels = button_labels(v)
            if labels:
                out["buttons"] = labels
        elif isinstance(v, str) and len(v) > 1:
            out[ROLE.get(kw.arg, kw.arg)] = v
    buttons = [out.pop(k) for k in BUTTON_ROLES if out.get(k)]
    if buttons:
        out["buttons"] = buttons
    return out


def gui_calls_in(node: ast.AST, path: str, opens: dict, own: frozenset[str] = frozenset(),
                 own_map: dict | None = None) -> list[dict]:
    """The calls that open a screen or lead to one, in the order of the file: gui.menu(...),
    self.gui.alert(...), Menu(...), Prompt(...). Each says its kind (`screen`: a screen is opened here;
    `presenting`: a screen built at another call is presented; `cross-app`: a call into another app),
    the screen class it opens (for a method of the GUI layer: the class the method instantiates), and
    the literal texts it passes, with those the method gives itself (AsyncGUI.error: title "Error!")."""
    out = []
    own_map = own_map or {}
    for sub in ast.walk(node):
        name = screen_call(sub, own_map.get(id(sub), own))
        if name is None:
            continue
        kind = call_kind(name)
        if kind != "screen":
            screen, texts = None, {}
        elif name in SCREEN_CLASSES:
            screen, texts = name, texts_of(sub, opens["init"].get(name))
        else:
            screen, defaults = opens["methods"].get(name, (None, {}))
            texts = {**defaults, **texts_of(sub, opens["params"].get(name))}
        out.append({"line": sub.lineno, "kind": kind, "call": name, "screen": screen, "texts": texts,
                    "source": f"src/{path}:{sub.lineno}"})
    out.sort(key=lambda c: (c["line"], c["call"]))
    return out


def what_calls_open(parsed: list[tuple[str, ast.AST]]) -> dict:
    """Of the tree: the parameters of every screen class's __init__ (by class name); for every method
    of the GUI layer named like a GUI method, its parameters without self, and the screen it opens
    with the literal texts it gives it (read from its own body: AsyncGUI.error opens an Alert with
    the title "Error!"); a method that instantiates no class is the screen (the loader)."""
    init: dict[str, list[str]] = {}
    for _, tree in parsed:
        for node in tree.body:
            if isinstance(node, ast.ClassDef) and node.name in SCREEN_CLASSES:
                for sub in node.body:
                    if isinstance(sub, ast.FunctionDef) and sub.name == "__init__":
                        init[node.name] = args_of(sub)[1:]
    methods: dict[str, tuple[str | None, dict]] = {}
    params: dict[str, list[str]] = {}
    for rel, tree in parsed:
        if not rel.startswith("gui/"):
            continue
        for node in tree.body:
            if not isinstance(node, ast.ClassDef):
                continue
            for sub in node.body:
                if isinstance(sub, (ast.FunctionDef, ast.AsyncFunctionDef)) and sub.name in GUI_METHODS:
                    params[sub.name] = args_of(sub)[1:]
                    methods[sub.name] = (sub.name, {})   # the method is the screen (the loader of show_loader)
                    for inner in ast.walk(sub):
                        if isinstance(inner, ast.Call) and isinstance(inner.func, ast.Name) and inner.func.id in SCREEN_CLASSES:
                            methods[sub.name] = (inner.func.id, texts_of(inner, init.get(inner.func.id)))
                            break
    return {"init": init, "methods": methods, "params": params}


def function_of(node: ast.FunctionDef | ast.AsyncFunctionDef, path: str, source: str, opens: dict,
                own: frozenset[str] = frozenset()) -> dict:
    return {"name": node.name, "line": node.lineno, "end": node.end_lineno,
            "async": isinstance(node, ast.AsyncFunctionDef), "args": args_of(node), "doc": docstring_of(node),
            "fingerprint": fingerprint(source, node), "gui_calls": gui_calls_in(node, path, opens, own)}


def inventory_module(path: str, tree: ast.AST, source: str, opens: dict, defs: dict) -> dict:
    mod = {"path": f"src/{path}", "lines": tree.body[-1].end_lineno if tree.body else 0, "digest": digest(source),
           "classes": [], "functions": [], "gui_calls": []}
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            mod["functions"].append(function_of(node, path, source, opens, frozenset()))
        elif isinstance(node, ast.ClassDef):
            cls = {"name": node.name, "line": node.lineno, "end": node.end_lineno,
                   "bases": [ast.unparse(b) for b in node.bases], "doc": docstring_of(node), "methods": [], "attributes": {}}
            for sub in node.body:
                if isinstance(sub, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    cls["methods"].append(function_of(sub, path, source, opens, defs.get((path, node.name), frozenset())))
                elif isinstance(sub, ast.Assign) and len(sub.targets) == 1 and isinstance(sub.targets[0], ast.Name):
                    v = literal(sub.value)
                    if isinstance(v, (str, int, float, bool, list)) or v is None:
                        cls["attributes"][sub.targets[0].id] = v
            mod["classes"].append(cls)
    own_map = own_of_calls(tree, defs, path)
    mod["gui_calls"] = gui_calls_in(tree, path, opens, frozenset(), own_map)
    return mod


def strings_in(path: str, tree: ast.AST, own_map: dict | None = None) -> list[dict]:
    """Every string literal of the module that could be a text, with what it is for."""
    docs: set[int] = set()
    gui: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            first = node.body[0] if node.body else None
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) and isinstance(first.value.value, str):
                docs.add(id(first.value))
        if screen_call(node, (own_map or {}).get(id(node), frozenset())) is not None and call_kind(
                screen_call(node, (own_map or {}).get(id(node), frozenset()))) == "screen":
            for part in [*node.args, *(kw.value for kw in node.keywords)]:
                for sub in ast.walk(part):
                    if isinstance(sub, ast.Constant):
                        gui.add(id(sub))
    out = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Constant) or not isinstance(node.value, str):
            continue
        s = node.value
        kind = "doc" if id(node) in docs else ("gui" if id(node) in gui else "text")
        if kind == "gui":
            if not s:   # a text a screen shows is kept whatever its shape, a word alone too ("Continue")
                continue
        elif len(s) < 3 or s.isidentifier() or s.startswith(("/", "m/", "b", "\\x")) or " " not in s and not s[0].isupper():
            continue
        if s.startswith("embit") or "import" in s:
            continue
        out.append({"text": s, "source": f"src/{path}:{node.lineno}", "kind": kind})
    return out


def build(legacy: Path) -> dict:
    """What the legacy tree gives: {"inventory": ..., "strings": ...}, as the two files are written."""
    try:
        commit = subprocess.run(["git", "-C", str(legacy), "rev-parse", "HEAD"], capture_output=True, text=True,
                                check=True).stdout.strip()
    except Exception:
        commit = "unknown"
    parsed = []
    for f in sorted((legacy / "src").rglob("*.py")):
        rel = f.relative_to(legacy / "src").as_posix()
        if "__pycache__" in rel:
            continue
        try:
            source = f.read_text()
            parsed.append((rel, source, ast.parse(source)))
        except SyntaxError as e:
            print(f"skip {rel}: {e}", file=sys.stderr)
    trees = [(rel, tree) for rel, _, tree in parsed]
    opens = what_calls_open(trees)
    defs = class_defs(trees)
    modules = [inventory_module(rel, tree, source, opens, defs) for rel, source, tree in parsed]
    strings = [s for rel, tree in trees for s in strings_in(rel, tree, own_of_calls(tree, defs, rel))]
    n_funcs = sum(len(m["functions"]) + sum(len(c["methods"]) for c in m["classes"]) for m in modules)
    sites = [c for m in modules for c in m["gui_calls"]]
    by_kind = {kind: sum(1 for c in sites if c["kind"] == kind) for kind in ("screen", "presenting", "cross-app")}
    strings.sort(key=lambda s: (s["source"], s["text"]))
    return {
        "inventory": {"legacy_commit": commit, "legacy_root": str(legacy), "module_count": len(modules),
                      "function_count": n_funcs, "gui_call_count": len(sites), "gui_calls_by_kind": by_kind,
                      "modules": modules},
        "strings": {"legacy_commit": commit, "count": len(strings), "strings": strings},
    }


def render(data: dict) -> str:
    return json.dumps(data, indent=1, ensure_ascii=False) + "\n"


def members(mod: dict) -> dict[str, tuple[str, dict]]:
    """The functions, classes and methods of a module, by `name` or `Class.name`."""
    out = {f["name"]: ("function", f) for f in mod["functions"]}
    for c in mod["classes"]:
        out[c["name"]] = ("class", c)
        for mt in c["methods"]:
            out[f"{c['name']}.{mt['name']}"] = ("method", mt)
    return out


def inventory_drift(tree: dict, filed: dict) -> list[str]:
    """How the inventory the tree gives differs from the one in the file, as lines (none: they agree).
    A module that differs is told by what differs in it: a function whose text moved (its
    fingerprint), a class whose attributes moved, its calls, its length. `legacy_root` is not compared."""
    out: list[str] = []
    for key in ("legacy_commit", "module_count", "function_count", "gui_call_count", "gui_calls_by_kind"):
        if tree.get(key) != filed.get(key):
            out.append(f"{key}: the tree gives {tree.get(key)}, the file says {filed.get(key)}")
    theirs = {m["path"]: m for m in filed.get("modules", [])}
    mine = {m["path"]: m for m in tree["modules"]}
    for path in sorted(mine):
        if path not in theirs:
            out.append(f"{path}: in the tree, not in the file")
            continue
        if mine[path] == theirs[path]:
            continue
        a, b = mine[path], theirs[path]
        said = False
        tm, fm = members(a), members(b)
        for name in sorted(tm):
            if name not in fm:
                out.append(f"{path}:{name}: in the tree, not in the file")
                said = True
            elif tm[name][1] != fm[name][1]:
                kind, x, y = tm[name][0], tm[name][1], fm[name][1]
                if kind == "class":   # its methods are told one by one below their own names
                    x = {k: v for k, v in x.items() if k != "methods"}
                    y = {k: v for k, v in y.items() if k != "methods"}
                    if x == y:
                        continue
                if kind == "class" and x.get("attributes") != y.get("attributes"):
                    out.append(f"{path}:{name}: attributes differ: {y.get('attributes')} in the file, {x.get('attributes')} in the tree")
                elif x.get("fingerprint") != y.get("fingerprint"):
                    out.append(f"{path}:{name}: the text of the {kind} differs (fingerprint {y.get('fingerprint')} in the file, {x.get('fingerprint')} in the tree)")
                else:
                    out.append(f"{path}:{name}: the {kind} differs ({', '.join(k for k in x if x.get(k) != y.get(k))})")
                said = True
        said = said or bool(out.extend(f"{path}:{name}: in the file, not in the tree" for name in sorted(fm) if name not in tm))
        rest = [k for k in a if k not in ("functions", "classes") and a.get(k) != b.get(k)]
        if rest:
            out.append(f"{path}: {', '.join(rest)} differ (digest {b.get('digest')} in the file, {a.get('digest')} in the tree)")
            said = True
        if not said:
            out.append(f"{path}: the tree differs from the file")
    out += [f"{path}: in the file, not in the tree" for path in sorted(theirs) if path not in mine]
    return out


def strings_drift(tree: list[dict], filed: list[dict]) -> list[str]:
    """How the strings the tree gives differ from those in the file, as lines (none: they agree)."""
    def keyed(rows: list[dict]) -> dict[tuple[str, str], str]:
        return {(s["source"], s["text"]): s.get("kind", "text") for s in rows}
    mine, theirs = keyed(tree), keyed(filed)
    out = [f"the tree gives {len(mine)} strings, the file says {len(theirs)}"] if len(mine) != len(theirs) else []
    for key in sorted(mine):
        if key not in theirs:
            out.append(f"{key[0]} {key[1][:60]!r}: in the tree, not in the file (kind {mine[key]})")
        elif theirs[key] != mine[key]:
            out.append(f"{key[0]} {key[1][:60]!r}: kind the tree gives {mine[key]}, the file says {theirs[key]}")
    for key in sorted(theirs):
        if key not in mine:
            out.append(f"{key[0]} {key[1][:60]!r}: in the file, not in the tree (kind {theirs[key]})")
    return out


def check(legacy: Path, out: Path) -> int:
    """Say of each file whether it is what the tree gives; 1 when one is not."""
    given = build(legacy)
    rc = 0
    for name, data, drift in (("inventory.json", given["inventory"], None), ("strings.json", given["strings"], None)):
        path = out / name
        rel = f"spec/legacy/{name}"
        if not path.exists():
            print(f"{name.split('.')[0]}: STALE {rel} is not there (run tools/extract_inventory.py)")
            rc = 1
            continue
        filed = json.loads(path.read_text(encoding="utf-8"))
        filed.pop("legacy_root", None)
        data.pop("legacy_root", None)
        if data == filed:
            if name == "inventory.json":
                print(f"inventory: {rel} is what the tree gives ({data['module_count']} modules, "
                      f"{data['function_count']} functions/methods, {data['gui_call_count']} GUI calls "
                      f"({data['gui_calls_by_kind']['screen']} open a screen), commit {data['legacy_commit']})")
            else:
                print(f"strings: {rel} is what the tree gives ({data['count']} strings)")
            continue
        rc = 1
        lines = (inventory_drift(data, filed) if name == "inventory.json"
                 else strings_drift(data["strings"], filed.get("strings", [])))
        label = name.split(".")[0]
        print(f"{label}: STALE {rel} is not what the tree gives:")
        for line in lines[:40]:
            print(f"  {line}")
        if len(lines) > 40:
            print(f"  ... and {len(lines) - 40} more")
    return rc


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--legacy-root", default=os.environ.get("SPECTER_LEGACY_ROOT") or "/root/src/specter-diy")
    ap.add_argument("--out", default=str(ROOT / "spec" / "legacy"))
    ap.add_argument("--check", action="store_true",
                    help="fail (exit 1) when the committed files are not what the legacy tree gives; writes nothing")
    args = ap.parse_args(argv)
    legacy = Path(args.legacy_root)
    out = Path(args.out)
    if args.check:
        return check(legacy, out)
    given = build(legacy)
    out.mkdir(parents=True, exist_ok=True)
    inv, strings = given["inventory"], given["strings"]
    (out / "inventory.json").write_text(render(inv), encoding="utf-8")
    (out / "strings.json").write_text(render(strings), encoding="utf-8")
    print(f"{inv['module_count']} modules, {inv['function_count']} functions/methods, {inv['gui_call_count']} GUI calls "
          f"({inv['gui_calls_by_kind']}), {strings['count']} strings -> {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
