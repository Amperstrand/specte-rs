#!/usr/bin/env python3
"""Static inventory of the legacy firmware: every module, class, function and
every GUI call site, extracted from the Python AST.

  python3 tools/extract_inventory.py [--legacy-root /root/src/specter-diy]
                                      [--out spec/legacy]

Writes:
  inventory.json  modules -> classes/functions (name, line, args, doc) and
                  the GUI calls they make (menu/alert/prompt/screens with the
                  literal titles/notes found at the call site)
  strings.json    every string literal of the GUI layer with file:line, i.e.
                  the complete set of texts a user can ever see

The legacy tree is MicroPython-flavoured Python 3; `ast` parses it as-is.
"""

from __future__ import annotations

import argparse
import ast
import json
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


def literal(node: ast.AST):
    """Return a python constant when the expression is one (f-strings become None)."""
    if isinstance(node, ast.Constant) and isinstance(node.value, (str, int, float, bool, type(None))):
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


def gui_calls_in(node: ast.AST, path: str) -> list[dict]:
    """Calls that open a screen: gui.menu(...), self.gui.alert(...), Menu(...), Prompt(...)."""
    out = []
    for sub in ast.walk(node):
        if not isinstance(sub, ast.Call):
            continue
        func = sub.func
        name = None
        if isinstance(func, ast.Attribute):
            name = func.attr
        elif isinstance(func, ast.Name):
            name = func.id
        if name not in GUI_METHODS and name not in SCREEN_CLASSES:
            continue
        if isinstance(func, ast.Name) and name in GUI_METHODS:
            continue  # plain function with the same name, not a GUI method
        call = {"line": sub.lineno, "call": name, "args": []}
        for arg in sub.args:
            v = literal(arg)
            if isinstance(v, str) and len(v) > 1:
                call["args"].append(v)
        for kw in sub.keywords:
            v = literal(kw.value)
            if isinstance(v, (str, int)) and kw.arg:
                call["args"].append(f"{kw.arg}={v!r}")
            elif isinstance(v, list) and kw.arg in ("buttons",):
                labels = []
                for item in v:
                    if isinstance(item, list) and len(item) >= 2 and isinstance(item[1], str):
                        labels.append(item[1])
                    elif isinstance(item, str):
                        labels.append(item)
                call["args"].append(f"{kw.arg}={labels}")
        call["source"] = f"src/{path}:{sub.lineno}"
        out.append(call)
    return out


def doc_of(node: ast.AST) -> str | None:
    d = ast.get_docstring(node)
    return " ".join(d.split())[:160] if d else None


def inventory_module(path: str, tree: ast.AST) -> dict:
    mod = {"path": f"src/{path}", "lines": tree.body[-1].end_lineno if tree.body else 0,
           "classes": [], "functions": [], "gui_calls": []}
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            mod["functions"].append({"name": node.name, "line": node.lineno, "async": isinstance(node, ast.AsyncFunctionDef),
                                     "args": args_of(node), "doc": doc_of(node), "gui_calls": gui_calls_in(node, path)})
        elif isinstance(node, ast.ClassDef):
            cls = {"name": node.name, "line": node.lineno,
                   "bases": [ast.unparse(b) for b in node.bases], "doc": doc_of(node), "methods": [], "attributes": {}}
            for sub in node.body:
                if isinstance(sub, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    cls["methods"].append({"name": sub.name, "line": sub.lineno,
                                           "async": isinstance(sub, ast.AsyncFunctionDef), "args": args_of(sub),
                                           "doc": doc_of(sub), "gui_calls": gui_calls_in(sub, path)})
                elif isinstance(sub, ast.Assign) and len(sub.targets) == 1 and isinstance(sub.targets[0], ast.Name):
                    v = literal(sub.value)
                    if isinstance(v, (str, int, float, bool, list)) or v is None:
                        cls["attributes"][sub.targets[0].id] = v
            mod["classes"].append(cls)
    mod["gui_calls"] = gui_calls_in(tree, path)
    return mod


def strings_in(path: str, tree: ast.AST) -> list[dict]:
    out = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            s = node.value
            if len(s) < 3 or s.isidentifier() or s.startswith(("/", "m/", "b", "\\x")) or " " not in s and not s[0].isupper():
                continue
            if s.startswith("embit") or "import" in s:
                continue
            out.append({"text": s, "source": f"src/{path}:{node.lineno}"})
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--legacy-root", default="/root/src/specter-diy")
    ap.add_argument("--out", default=str(ROOT / "spec" / "legacy"))
    args = ap.parse_args()
    legacy = Path(args.legacy_root)
    try:
        commit = subprocess.run(["git", "-C", str(legacy), "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
    except Exception:
        commit = "unknown"
    modules = []
    strings = []
    for f in sorted((legacy / "src").rglob("*.py")):
        rel = f.relative_to(legacy / "src").as_posix()
        if "__pycache__" in rel:
            continue
        try:
            tree = ast.parse(f.read_text())
        except SyntaxError as e:
            print(f"skip {rel}: {e}", file=sys.stderr)
            continue
        modules.append(inventory_module(rel, tree))
        strings.extend(strings_in(rel, tree))
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    n_funcs = sum(len(m["functions"]) + sum(len(c["methods"]) for c in m["classes"]) for m in modules)
    n_gui = sum(len(m["gui_calls"]) + sum(len(fn["gui_calls"]) for fn in m["functions"])
                + sum(len(mt["gui_calls"]) for c in m["classes"] for mt in c["methods"]) for m in modules)
    (out / "inventory.json").write_text(json.dumps({
        "legacy_commit": commit, "legacy_root": str(legacy), "module_count": len(modules),
        "function_count": n_funcs, "gui_call_count": n_gui, "modules": modules}, indent=1, ensure_ascii=False) + "\n")
    strings.sort(key=lambda s: (s["source"], s["text"]))
    (out / "strings.json").write_text(json.dumps({"legacy_commit": commit, "count": len(strings), "strings": strings},
                                                 indent=1, ensure_ascii=False) + "\n")
    print(f"{len(modules)} modules, {n_funcs} functions/methods, {n_gui} GUI call sites, {len(strings)} strings -> {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
