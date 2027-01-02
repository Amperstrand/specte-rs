#!/usr/bin/env python3
"""Mechanical inventory of the upstream SeedSigner Python tree (AST, no execution).

Usage: python3 -I inventory_seedsigner_ast.py <repo-root> <out.json> [<out.md>]

Emits, per module: classes (bases, methods, string labels seen in the class body),
module-level constants that look like screen/input settings, and the set of imported
top-level modules. Nothing of the tree is imported or run.
"""
import ast
import json
import os
import sys
from collections import Counter, defaultdict


def dotted(node):
    try:
        return ".".join(p.value for p in node.names) + ("" if not node.names else "")
    except Exception:
        return "?"


def import_roots(tree):
    roots = Counter()
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            for a in n.names:
                roots[a.name.split(".")[0]] += 1
        elif isinstance(n, ast.ImportFrom) and n.level == 0 and n.module:
            roots[n.module.split(".")[0]] += 1
    return roots


def strings_in(node, limit=400):
    out = []
    for n in ast.walk(node):
        if isinstance(n, ast.Constant) and isinstance(n.value, str):
            s = n.value.strip()
            if 1 <= len(s) <= 80 and "\n" not in s and s not in out:
                out.append(s)
        if len(out) >= limit:
            break
    return out


def class_info(node, path):
    bases = []
    for b in node.bases:
        bases.append(ast.unparse(b) if hasattr(ast, "unparse") else dotted(b))
    methods = []
    for m in node.body:
        if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef)):
            args = [a.arg for a in m.args.args]
            methods.append({"name": m.name, "line": m.lineno, "args": args})
        elif isinstance(m, ast.ClassDef):
            methods.append({"name": m.name, "line": m.lineno, "args": [], "nested": True})
    doc = ast.get_docstring(node) or ""
    return {
        "file": path,
        "line": node.lineno,
        "name": node.name,
        "bases": bases,
        "doc": doc.strip().split("\n")[0][:120],
        "methods": methods,
        "strings": strings_in(node),
    }


def constants(tree, path):
    out = []
    for n in tree.body:
        targets = []
        if isinstance(n, ast.Assign):
            targets = [t.id for t in n.targets if isinstance(t, ast.Name)]
        elif isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name):
            targets = [n.target.id]
        for t in targets:
            if t.isupper():
                try:
                    v = ast.literal_eval(n.value)
                except Exception:
                    continue
                if isinstance(v, (int, float, str, bool, tuple, list, dict)) and len(repr(v)) <= 200:
                    out.append({"name": t, "value": v, "line": n.lineno})
    return out


def main():
    root, out_json = sys.argv[1], sys.argv[2]
    out_md = sys.argv[3] if len(sys.argv) > 3 else None
    src = os.path.join(root, "src")
    modules = {}
    imports = Counter()
    n_files = 0
    n_lines = 0
    for dp, _, fns in os.walk(src):
        for fn in sorted(fns):
            if not fn.endswith(".py"):
                continue
            p = os.path.join(dp, fn)
            rel = os.path.relpath(p, root)
            with open(p, encoding="utf-8") as f:
                text = f.read()
            try:
                tree = ast.parse(text)
            except SyntaxError as e:
                modules[rel] = {"error": str(e)}
                continue
            n_files += 1
            n_lines += text.count("\n")
            imports.update(import_roots(tree))
            classes = [class_info(n, rel) for n in ast.walk(tree) if isinstance(n, ast.ClassDef)]
            funcs = [
                {"name": n.name, "line": n.lineno, "args": [a.arg for a in n.args.args]}
                for n in tree.body
                if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
            ]
            modules[rel] = {
                "lines": text.count("\n"),
                "classes": classes,
                "functions": funcs,
                "constants": constants(tree, rel),
            }
    all_classes = [c for m in modules.values() for c in m.get("classes", [])]
    stdlib = {"os", "sys", "time", "re", "math", "json", "typing", "dataclasses", "enum", "logging",
              "threading", "collections", "functools", "io", "base64", "hashlib", "random", "inspect",
              "abc", "copy", "datetime", "traceback", "urllib", "qrcode", "PIL", "sdcard", "seedsigner",
              "settings", "helpers", "views", "controllers", "models", "menus", "shared"}
    result = {
        "root": root,
        "files": n_files,
        "lines": n_lines,
        "classes": len(all_classes),
        "imports": dict(imports.most_common()),
        "third_party_imports": sorted(k for k in imports if k not in stdlib),
        "modules": modules,
    }
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(result, f, indent=1, ensure_ascii=False)
    if out_md:
        with open(out_md, "w", encoding="utf-8") as f:
            f.write(f"# SeedSigner AST inventory\n\nRoot: `{root}`  \nFiles: {n_files}  Lines: {n_lines}  Classes: {len(all_classes)}\n\n")
            f.write("## Third-party imports\n\n" + ", ".join(f"`{k}` ({imports[k]})" for k in result["third_party_imports"]) + "\n\n")
            f.write("## Classes by module\n\n")
            for mod in sorted(modules):
                m = modules[mod]
                if "error" in m or not m["classes"]:
                    continue
                f.write(f"### {mod} ({m['lines']} lines)\n\n")
                for c in m["classes"]:
                    b = f" ({', '.join(c['bases'])})" if c["bases"] else ""
                    f.write(f"- `{c['name']}`{b} L{c['line']}: {c['doc']}\n")
                    if c["methods"]:
                        f.write("  - methods: " + ", ".join(x["name"] for x in c["methods"]) + "\n")
    print(json.dumps({k: result[k] for k in ("files", "lines", "classes", "third_party_imports")}))


if __name__ == "__main__":
    main()
