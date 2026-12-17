#!/usr/bin/env python3
"""The shared index of the source symbols of the tree (docs/source-refs.md).

  .venv/bin/python tools/source_index.py                    # the counts of what it holds
  .venv/bin/python tools/source_index.py --out build/source-index.json
  .venv/bin/python tools/source_index.py --check-root DIR   # two runs, one answer

One index, several consumers: `tools/symbol_refs.py` resolves the references of
`port/ledger.json` through it, `tools/obligations.py` cites a symbol by it, and
`tools/port.py` builds its context packets and impact reports from it. What it holds:

  symbols   the Rust and Python source symbols: crate or package, module,
            qualified name, kind (function, method, test, struct, enum, trait,
            ...), the file and the lines where they are today, their signature
            and three fingerprints - of the signature, of the structure and of
            the raw text. The structural one keeps every operator, literal,
            string and macro call and drops only whitespace and comments, so a
            reformat of the source leaves it what it was while a change of
            content does not.
  entities  the named things of the data: the states, commands, transitions,
             screens and their inputs, and stories of the spec, the rows of the
             port map, the items of the legacy map and the entries of the research
             registry - cited by their id wherever they move inside their file.

The index is derived data, never canonical: two runs on one tree give the same
bytes (no timestamp, no absolute path, no order of a set), and nothing is
written unless `--out` says so. It is not a semantic call graph either: the
symbols come out of the syntax - the Python AST, and a scanner of Rust items
that reads what a line-oriented reader can (an item a macro defines is not
seen, and no type is resolved). What depends on what is not claimed here.

Rust module paths are read from the file tree (a file under `src/` is the
module its path says) and from the `mod x { ... }` blocks a file holds. An
integration test under `tests/` is its own target, named as one: the symbol
`specte-device::tests::review::a_slide_on_the_panel...` is the test `a_slide_...`
of the target `review` of the crate `specte-device`. A method's qualified name
is `Type::name` in whatever impl block or file of its crate it stands, inherent
or trait: moving it between files is not a change of identity; the trait an
impl implements is kept beside. `cfg` conditions are kept as attributes.
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUST_ROOT, PY_ROOTS = "rust", ("python", "tools")
SKIP_DIRS = frozenset(("__pycache__", "target", "build", ".venv", ".git", "node_modules", "upload", "download"))
SCHEMA = "source-index/1"
HEX = 16  # the digits of a fingerprint, as the legacy inventory keeps them

ITEM = re.compile(r"^\s*(?:(?:pub(?:\s*\([^)]*\))?\s+)?(?:(?:unsafe|async|const)\s+)*(?:extern\s+\"[^\"]*\"\s+)?)?"
                  r"(fn|struct|enum|union|trait|type|const|static|macro_rules)(?:\s+mut)?\s+([A-Za-z_][A-Za-z0-9_]*)")   # `const mut X`: X is the item
MOD = re.compile(r"^\s*(?:(?:pub(?:\s*\([^)]*\))?|unsafe)\s+)*mod\s+([A-Za-z_][A-Za-z0-9_]*)\s*(\{|;)")
IMPL = re.compile(r"^\s*(?:unsafe\s+)?impl\b")
GENERIC = re.compile(r"<[^<>]*(?:<[^<>]*>[^<>]*)*>")
FEATURE = re.compile(r'feature\s*=\s*"([^"]+)"')
TEST_ATTR = re.compile(r"\btest\]")
CFG_TEST = re.compile(r"cfg\s*\(\s*test\s*\)")


def fp(text: str, digits: int = HEX) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:digits]


def rust_fp_struct(text: str) -> str:
    """The structure of a piece of Rust: its comments blanked, its whitespace gone,
    and its string and char literals kept verbatim beside it - a reformat of the
    same code gives this what it was, a change of content does not. (A change
    that only merges tokens together - `let x` to `letx` - is not a reformat
    any compiler accepts, and is beyond this rule.) The literals are the ones
    the reader of the file meets, in its order - not what a pattern finds in
    the text, which a quote inside a char literal (`'"'`) would lead astray."""
    literals: list[str] = []
    blanked = blank_rust_comments(text, strings_too=True, literals=literals)
    return fp(re.sub(r"\s+", "", blanked)) + "|" + fp("".join(literals))


def line_of_offset(text: str, offset: int) -> int:
    return text.count("\n", 0, offset) + 1


def raw_opens_at(text: str, i: int) -> tuple[int, int] | None:
    """A raw string opens where the word at `i` begins (`r"..."`, `r#"..."#`, and
    the same as a byte string, `br#"..."#` or `rb"..."`): (where that word
    begins, where its hashes or its quote stand), or None when no raw string
    does. The prefix is a word of its own: `for` ends in `r` and opens nothing."""
    k = i
    while k > 0 and (text[k - 1].isalnum() or text[k - 1] == "_"):
        k -= 1
    if text[k:i + 1] not in ("r", "br", "rb", "cr", "rc"):
        return None
    j = i + 1
    if j < len(text) and text[j] == '"':
        return k, j
    hashes = j
    while hashes < len(text) and text[hashes] == "#":
        hashes += 1
    if hashes > j and hashes < len(text) and text[hashes] == '"':
        return k, j
    return None


def blank_rust_comments(text: str, strings_too: bool = False, literals: list[str] | None = None) -> str:
    """The text with `//` line comments and (nested) `/* */` blocks blanked to
    spaces - same length, same lines, so an offset in it is one in the source -
    and, when `strings_too`, with the inside of every string and char literal
    blanked as well (the quotes stay, so the reader sees a string is there).
    Strings and char literals are read by their own rules (`r#"..."#` by its
    hashes, a lifetime `'a` is not the char literal `'{'`). Brace matching runs
    on the `strings_too` copy; a list given as `literals` receives every literal
    that copy blanked, as it stands in the source, for the fingerprints."""
    out = list(text)
    i, n = 0, len(text)

    def blank(a: int, b: int) -> None:
        for k in range(a + 1, min(b - 1, n - 1)):
            if out[k] != "\n":
                out[k] = " "
        if literals is not None:
            literals.append(text[a:b])

    while i < n:
        c = text[i]
        if c == "/" and i + 1 < n and text[i + 1] == "/":
            j = text.find("\n", i)
            j = n if j < 0 else j
            for k in range(i, j):
                out[k] = " "
            i = j
        elif c == "/" and i + 1 < n and text[i + 1] == "*":
            depth, start = 1, i
            i += 2
            while i < n and depth:
                if text.startswith("/*", i):
                    depth, i = depth + 1, i + 2
                elif text.startswith("*/", i):
                    depth, i = depth - 1, i + 2
                else:
                    i += 1
            for k in range(start, i):
                if out[k] != "\n":
                    out[k] = " "
        elif c == '"':
            j = i + 1
            while j < n:
                if text[j] == "\\":
                    j += 2
                elif text[j] == '"':
                    break
                else:
                    j += 1
            j = j + 1 if j < n else n
            if strings_too:
                blank(i, j)
            i = j
        elif c in "rb" and (raw := raw_opens_at(text, i)) is not None:
            word, k = raw
            hashes = 0
            while k < n and text[k] == "#":
                hashes, k = hashes + 1, k + 1
            end = '"' + "#" * hashes
            if k < n and text[k] == '"':
                k += 1   # searched for past the opening quote: `r"}"` is a string of one char
            j = text.find(end, k)
            j = n if j < 0 else j + len(end)
            if strings_too:
                blank(word, j)
            i = j
        elif c == "'" and i + 1 < n and (text[i + 1] == "\\" or i + 2 < n and text[i + 2] == "'" and text[i + 1] != "'"):
            # a char literal: `'X'` of one character, or `'\n'` by its escape. A
            # lifetime is `'a` or `'static`: an identifier, whose quote never
            # closes one after a single character.
            j = i + 1
            while j < n:
                if text[j] == "\\":
                    j += 2
                elif text[j] == "'":
                    break
                else:
                    j += 1
            j = j + 1 if j < n else n
            if strings_too:
                blank(i, j)
            i = j
        else:
            i += 1
    return "".join(out)


def block_end(clean: str, open_at: int) -> int:
    """Where the block that opens at `open_at` closes (the offset of its `}`)."""
    depth = 0
    for i in range(open_at, len(clean)):
        if clean[i] == "{":
            depth += 1
        elif clean[i] == "}":
            depth -= 1
            if depth == 0:
                return i
    return len(clean) - 1


def item_shape(clean: str, at: int, body: bool = True) -> tuple[int | None, int | None]:
    """(where the `{` that opens the body of the item at `at` stands, where the
    `;` that ends the item without a body stands): one of the two, or neither
    when the text ends first. A `;` inside brackets is no terminator - it is
    one of a type (`[u8; 32]`, which made a function of such a parameter end at
    its signature) - a `{` inside them is a const block, not the body, and the
    `<...>` of generics counts with them (a const generic's `{ 1 + 2 }` is no
    body either). With `body` false no `{` is one: the initializer of a const
    or a static is the item, whole, through the `;` that ends it."""
    brackets = braces = angles = 0
    for i in range(at, len(clean)):
        c = clean[i]
        before = clean[i - 1] if i > at else ""
        if c in "([":
            brackets += 1
        elif c in ")]":
            brackets = max(0, brackets - 1)
        elif c == "<" and not brackets and not braces and (before.isalnum() or before in "_>"):
            angles += 1
        elif c == ">" and not brackets and not braces and angles and before not in "-=":
            angles -= 1
        elif c == "{":
            if body and not brackets and not braces and not angles:
                return i, None
            braces += 1
        elif c == "}":
            braces = max(0, braces - 1)
        elif c == ";" and not brackets and not braces and not angles:
            return None, i
    return None, None


def find_body(clean: str, at: int) -> tuple[int, int] | None:
    """(open, close) of the body of the item at `at`, when it has one."""
    open_at, _ = item_shape(clean, at)
    return None if open_at is None else (open_at, block_end(clean, open_at))


class Ctx:
    """What a line of a Rust file is inside: a mod block, an impl (the type it
    is for, the trait it implements), a trait or a fn body (nothing is an item
    inside one), or another item (a struct, an enum) that holds no items."""

    __slots__ = ("kind", "name", "cfg", "end", "trait", "attrs", "head")

    def __init__(self, kind: str, name: str, cfg: list[str], end: int, trait: str = "",
                 attrs: tuple[str, ...] = (), head: str = "") -> None:
        self.kind, self.name, self.cfg, self.end, self.trait = kind, name, cfg, end, trait
        self.attrs = attrs   # the attributes above the block, as written: part of what stands inside it
        self.head = head     # and so is its own header (`impl S<u32> for T where ..`): what it is for


def impl_head(clean: str, at: int) -> tuple[str, str, int] | None:
    """(the type an impl is for, the trait it implements or "", where its block
    closes), read from the head between `impl` and the `{` that opens the body.
    The type is the last path of the head with its generics off; `impl Trait
    for Type` keeps them apart."""
    open_at, _ = item_shape(clean, at)
    if open_at is None:
        return None
    head = clean[at:open_at].strip()
    head = re.sub(r"\s+where\b.*$", "", head, flags=re.S).strip()
    trait, target = "", head[4:].strip()   # past `impl`
    if " for " in head:
        left, right = head.split(" for ", 1)
        trait, target = left[4:].strip(), right.strip()
    target = re.sub(GENERIC, "", target.split(" where ")[0]).strip()
    target = target.split()[-1] if target.split() else target
    target = target.replace("!", "").strip()
    return target, trait.split("<")[0].strip(), block_end(clean, open_at)


def read_rust_file(path: Path, rel: str, crate: str, module: str, test_target: str | None,
                   declared: dict[str, tuple[str, ...]] | None = None,
                   declared_attrs: tuple[str, ...] = ()) -> list[dict]:
    """The symbols of one Rust file. Items are read at mod, impl and trait
    level; nothing inside a fn body is an item. A `mod x;` (no body) is kept as
    a module of its file: the file of it carries its symbols. The attributes
    above such a declaration are noted in `declared` by the module they
    declare, and given back (`declared_attrs`) when that file is read: they
    stand over its items as the attributes of an inline block do."""
    text = path.read_text(encoding="utf-8", errors="replace")
    clean = blank_rust_comments(text)              # strings kept: the headers read them
    scan = blank_rust_comments(text, strings_too=True)   # strings blanked: braces are counted outside them
    out: list[dict] = []
    # the declaration of this file's module, when it carries attributes: under them every item of the file stands
    stack: list[Ctx] = ([Ctx("decl", "", [f for a in declared_attrs for f in FEATURE.findall(a)], len(text) + 1,
                              attrs=declared_attrs)] if declared_attrs else [])
    attrs: list[str] = []

    def cfg_here() -> list[str]:
        return [c for ctx in stack for c in ctx.cfg] + [f for a in attrs for f in FEATURE.findall(a)]

    def is_test_attr() -> bool:
        return any(TEST_ATTR.search(a) for a in attrs)

    def mod_of() -> str:
        return "::".join(p for p in [module] + [c.name for c in stack if c.kind == "mod"] if p)   # the root of a crate is no segment

    def owner_of() -> tuple[str | None, list[str]]:
        for ctx in reversed(stack):
            if ctx.kind == "impl":
                return ctx.name, ([ctx.trait] if ctx.trait else [])
            if ctx.kind == "trait":
                return ctx.name, []
        return None, []

    def emit(kind: str, name: str, at: int, header: str, body: tuple[int, int] | None,
             test_target: str | None) -> None:
        owner, traits = owner_of()
        mod = mod_of()
        # a test is a fn `#[test]` stands above - at the root of a crate, under its `cfg(test)`,
        # or in a file of its own under `tests/`; a helper fn beside those tests is a function
        is_test = kind == "fn" and is_test_attr()
        qualified = "::".join(p for p in (mod, owner, name) if p)
        # the attributes above the item are part of what it is: `#[ignore]`, `#[cfg(..)]`,
        # `#[should_panic]` change what the item does without a sign in the item itself -
        # and so are the attributes and the headers of the blocks it stands in (an impl under
        # cfg; `impl S<u32>` is not `impl S<u64>`: the method is for another type)
        body_text = ("".join(c.attrs and "".join(c.attrs) or "" for c in stack)
                     + "".join(c.head for c in stack) + "".join(attrs)
                     + (text[at:body[1] + 1] if body else text[at:at + len(header)]))
        out.append({
            "id": "::".join(p for p in (crate, qualified) if p) if qualified else name,
            "crate": crate, "module": mod, "name": name, "owner": owner or "",
            "qualified": qualified,
            "kind": "test" if is_test else {"fn": "method" if owner else "function"}.get(kind, kind),
            "lang": "rust", "path": rel, "line": line_of_offset(text, at),
            "end": line_of_offset(text, body[1] if body else at + len(header) - 1),   # through what it is
            "signature": " ".join(header.split())[:400],
            "fp_sig": fp(" ".join(header.split())),
            "fp_struct": rust_fp_struct(body_text),
            "fp_text": fp(body_text),
            "cfg": sorted(set(cfg_here())), "traits": sorted(set(traits)),
            "test_target": test_target or "",
        })

    offset = 0
    while offset < len(scan):
        nl = scan.find("\n", offset)
        if nl < 0:
            nl = len(scan)
        line, start = scan[offset:nl], offset   # what an item is read from: nothing inside a string is one
        offset = nl + 1
        stripped = line.strip()
        if not stripped:
            continue
        while stack and start > stack[-1].end:
            stack.pop()
        at = start + (len(line) - len(line.lstrip()))
        if stripped.startswith("#["):
            # the attribute(s) above an item, one line or several: gathered as they are
            # written (a string inside one keeps what it holds, `feature = "wallet"`),
            # and the rest of the line after them read as the item it is. The balance
            # is read in the blanked twin, the text in the original, at one set of offsets.
            s, o = line, text[start:nl]
            while True:
                lead = len(s) - len(s.lstrip())
                if not s.lstrip().startswith("#["):
                    break
                depth, k = 0, lead - 1
                for k in range(lead, len(s)):
                    if s[k] == "[":
                        depth += 1
                    elif s[k] == "]":
                        depth -= 1
                        if depth == 0:
                            break
                if depth != 0:   # the attribute goes on past this line
                    nn = scan.find("\n", offset)
                    nn = len(scan) if nn < 0 else nn
                    s, o = s + "\n" + scan[offset:nn], o + "\n" + text[offset:nn]
                    offset = nn + 1
                    continue
                attrs.append(o[lead:k + 1])
                s, o = s[k + 1:], o[k + 1:]
                at = start + k + 1 + (len(s) - len(s.lstrip()))
            if not s.strip():
                continue
            stripped = s.strip()   # `#[cfg(test)] mod tests {`, one line
        if stripped.startswith("}"):
            continue
        mod = MOD.match(stripped)
        if mod and not any(c.kind == "fn" for c in stack):
            if mod.group(2) == "{":
                open_at = scan.find("{", at)
                stack.append(Ctx("mod", mod.group(1), [f for a in attrs for f in FEATURE.findall(a)]
                                 + ([] if not any(CFG_TEST.search(a) for a in attrs) else ["test"]),
                                 block_end(scan, open_at), attrs=tuple(attrs), head=f"mod {mod.group(1)}"))
            else:
                emit("mod", mod.group(1), at, stripped, None, None)
                if declared is not None and attrs:
                    declared.setdefault("::".join(p for p in (crate, mod_of(), mod.group(1)) if p), tuple(attrs))
            attrs = []
            continue
        if IMPL.match(stripped) and not any(c.kind == "fn" for c in stack):
            head = impl_head(scan, at)
            if head:
                target, trait, end = head
                # what a method inherits is the header of its impl (to the `{` that opens it), not its
                # siblings: a change in one method is no change in another
                stack.append(Ctx("impl", target, [f for a in attrs for f in FEATURE.findall(a)], end, trait,
                                 attrs=tuple(attrs), head=text[at:item_shape(scan, at)[0] or end]))
            attrs = []
            continue
        item = ITEM.match(stripped)
        if item and not any(c.kind == "fn" for c in stack):
            kind, name = item.group(1), item.group(2)
            open_at, semi = item_shape(scan, at)
            body = None if open_at is None else (open_at, block_end(scan, open_at))
            header_end = open_at if open_at is not None else (semi if semi is not None else at + len(stripped))
            if kind in ("const", "static"):
                # the initializer is the item: a block of it (`if false { 1 } else { 2 }`, a closure)
                # is no body, and no part of it stands outside what the item is
                end = item_shape(scan, at, body=False)[1]
                if end is not None:
                    open_at, body, header_end = None, None, end + 1
            header = clean[at:header_end].strip() or stripped
            if kind == "fn":
                emit("fn", name, at, header, body, test_target if test_target else None)
                if body:
                    stack.append(Ctx("fn", name, [], body[1]))
            elif kind in ("struct", "union", "enum", "type", "const", "static"):
                emit(kind, name, at, header, body, None)
                if body and kind in ("struct", "union", "enum"):
                    stack.append(Ctx("item", name, [], body[1]))
            else:   # trait, macro_rules
                emit(kind, name, at, header, body, None)
                if kind == "trait" and body:
                    stack.append(Ctx("trait", name, [f for a in attrs for f in FEATURE.findall(a)], body[1],
                                     attrs=tuple(attrs), head=text[at:body[0]]))
                elif body:
                    stack.append(Ctx("item", name, [], body[1]))
            attrs = []
            continue
        if not stripped.startswith(("use", "let", "extern", "crate", "self", "super", "pub use")):
            attrs = []   # whatever else it is, the attributes above it were not its
        elif stripped.startswith("use"):
            attrs = []
    return out


def crate_of(path: Path, root: Path) -> tuple[str, str, str | None]:
    """(crate, module path from the crate's root, integration-test target) of a
    Rust file: the deepest Cargo.toml above it names the crate; a file under
    `src/` is the module its path says; one under `tests/` is its own target."""
    rel = path.resolve().relative_to(root.resolve()).as_posix()
    parts = rel.split("/")
    crate, inner = "", [p for p in parts[:-1] if p not in (RUST_ROOT, "src")]
    for i in range(len(parts) - 1, 0, -1):
        toml = root / Path(*parts[:i]) / "Cargo.toml"
        if toml.is_file():
            m = re.search(r'^name\s*=\s*"([^"]+)"', toml.read_text(encoding="utf-8"), re.M)
            if m:
                crate, inner = m.group(1), parts[i:]
                break
    target = None
    if inner[:1] == ["tests"] and len(inner) == 2 and inner[1].endswith(".rs"):
        target = inner[1][:-3]   # the integration tests of the crate: a target of its own
        inner = ["tests", target]
    elif inner and inner[-1] in ("lib.rs", "main.rs", "mod.rs"):
        inner = inner[:-1]
    elif inner and inner[-1].endswith(".rs"):
        inner = inner[:-1] + [inner[-1][:-3]]
    if inner[:1] == ["src"]:
        inner = inner[1:]
    module = "::".join(p for p in inner if p and p != "mod.rs")
    return crate, module, target


def source_files(root: Path, suffix: str) -> list[tuple[Path, str]]:
    """Every file of `suffix` under `root`, its relative path beside it - and no
    descent into a directory no source is in (a build, a target dir, a venv:
    walking those for nothing is what made an index of a worked-in tree slow)."""
    root = Path(root).resolve()
    out = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        for name in sorted(filenames):
            if name.endswith(suffix):
                path = Path(dirpath) / name
                out.append((path, path.resolve().relative_to(root).as_posix()))
    return out


def rust_symbols(root: Path) -> list[dict]:
    files = [(path, RUST_ROOT + "/" + rel, *crate_of(path, root)) for path, rel in source_files(root / RUST_ROOT, ".rs")]
    declared: dict[str, tuple[str, ...]] = {}
    out = []
    for path, rel, crate, module, target in files:
        out += read_rust_file(path, rel, crate, module, target, declared)
    for path, rel, crate, module, target in files:
        # a file whose module is declared under attributes (`#[cfg(feature = "one")] mod foo;`)
        # is read once more with them, its first reading dropped: every one of its
        # symbols stands under them, as the items of an inline block stand under its own
        attrs = declared.get("::".join(p for p in (crate, module) if p))
        if attrs:
            out = [s for s in out if s["path"] != rel]
            out += read_rust_file(path, rel, crate, module, target, None, attrs)
    return out


# -------------------------------------------------------------------- the Python reader

def py_signature(node) -> str:
    a = node.args
    args = [x.arg for x in a.posonlyargs + a.args]
    if a.vararg:
        args.append("*" + a.vararg.arg)
    args += [x.arg for x in a.kwonlyargs]
    if a.kwarg:
        args.append("**" + a.kwarg.arg)
    prefix = "async def" if isinstance(node, ast.AsyncFunctionDef) else "def"
    return f"{prefix} {node.name}({', '.join(args)})"


def py_fp_struct(node) -> str:
    """The structure of a function, method or class with its docstring off: a
    reformat of the same code keeps it, a change of content does not - in the
    body, and in what stands around it as well: the arguments and their
    defaults, the decorators, the bases of a class. The Python block structure
    is the AST itself, so this is the AST dumped, without the places in the
    file."""
    whole = node.body
    if whole and isinstance(whole[0], ast.Expr) and isinstance(whole[0].value, ast.Constant) \
            and isinstance(whole[0].value.value, str):
        node.body = whole[1:]   # the docstring is said in words, not in structure
    try:
        return fp(ast.dump(node, annotate_fields=False, include_attributes=False))
    except Exception:
        return fp(";".join(getattr(ast, "unparse", str)(stmt) for stmt in node.body))
    finally:
        node.body = whole   # the node as the reader keeps it stays what it was


def py_symbols(root: Path) -> list[dict]:
    """The Python symbols of the tree: every `.py` file of it, wherever it
    stands (the harness, the tools, and the tests the Rust crates keep beside
    them); a module's identity is its path."""
    out = []

    def emit(node, module: str, rel: str, source: str, owner: str | None, bases: list[str], kind: str) -> None:
        qname = module.replace(".", "::") + ("::" + owner if owner else "") + "::" + node.name
        seg = ast.get_source_segment(source, node) or ""
        is_test = bool(re.match(r"test_", node.name)) or kind == "method" and node.name.startswith("test")
        signature = py_signature(node) if kind != "class" else f"class {node.name}({', '.join(bases)})"
        out.append({
            "id": qname, "crate": module.split(".")[0], "module": module, "name": node.name,
            "owner": owner or "", "qualified": qname,
            "kind": "test" if is_test else kind,
            "lang": "python", "path": rel, "line": node.lineno, "end": node.end_lineno or node.lineno,
            "signature": signature[:400], "fp_sig": fp(signature),
            "fp_struct": py_fp_struct(node), "fp_text": fp(seg),
            "cfg": [], "traits": bases, "test_target": "",
        })

    for path, rel in source_files(root, ".py"):
        module = py_module_of(rel)
        source = path.read_text(encoding="utf-8", errors="replace")
        try:
            tree = ast.parse(source)
        except SyntaxError:
            continue

        def walk(nodes, chain: list[str], in_class: bool, bases: list[str]):
            # `chain` is what a definition stands in - its class, the function a closure is
            # defined in, a class inside one - and is part of its identity: the `helper`
            # of one function is not the `helper` of another
            owner = "::".join(chain) or None
            for node in nodes:
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    emit(node, module, rel, source, owner, bases if in_class else [],
                         "method" if in_class else "function")
                    walk(node.body, chain + [node.name], False, [])
                elif isinstance(node, ast.ClassDef):
                    cls_bases = [ast.unparse(b) for b in node.bases]
                    emit(node, module, rel, source, owner, cls_bases, "class")
                    walk(node.body, chain + [node.name], True, cls_bases)
                elif isinstance(node, (ast.If, ast.Try, ast.For, ast.While, ast.With)):
                    for sub in (node.body + getattr(node, "orelse", []) + getattr(node, "finalbody", [])):
                        walk([sub], chain, in_class, bases)

        walk(tree.body, [], False, [])
    return out


def py_module_of(rel: str) -> str:
    parts = rel.split("/")
    parts[-1] = parts[-1][:-3]
    return ".".join(p for p in parts if p != "__init__" and not p.startswith("."))   # a hidden directory is no segment


# -------------------------------------------------------------------- the data entities

def entity(path: str, entity_type: str, eid: str, what: str = "") -> dict:
    return {"kind": "entity", "entity_type": entity_type, "id": eid, "path": path, "what": what}


def data_entities(root: Path) -> list[dict]:
    """The named things of the data files, cited by their id wherever they move
    inside their file. Read as plain JSON: no harness, no spec model, no tree."""
    root = Path(root).resolve()
    out: list[dict] = []

    def read(rel: str):
        try:
            return json.loads((root / rel).read_text(encoding="utf-8"))
        except Exception:
            return None

    screens = read("spec/screens.json")
    for tpl, block in ((screens or {}).get("screens", {}) or {}).items():
        out.append(entity("spec/screens.json", "screen", tpl))
        # an input of a template is named by the template and by its own text, as the spec
        # writes it - a `toggle switch` of two templates is two inputs
        for inp in (block.get("inputs") or []) if isinstance(block, dict) else []:
            out.append(entity("spec/screens.json", "screen-input", f"input.{tpl}.{inp}"))
    flows_dir = root / "spec" / "flows"
    if flows_dir.is_dir():
        for f in sorted(flows_dir.glob("*.json")):
            rel = f.resolve().relative_to(root).as_posix()
            try:
                d = json.loads(f.read_text(encoding="utf-8"))
            except Exception:
                continue
            for s in d.get("states", {}):
                out.append(entity(rel, "state", s))
            for c in d.get("commands", []):
                if isinstance(c, dict) and c.get("id"):
                    out.append(entity(rel, "command", c["id"]))
            for t in d.get("transitions", []):
                if isinstance(t, dict):
                    key = f"{t.get('from')}.{t.get('do')}.{t.get('arg') or ''}"
                    out.append(entity(rel, "transition", key,
                                     f"-> {t.get('to') or t.get('push') or t.get('pipeline')}"))
    stories_dir = root / "spec" / "stories"
    if stories_dir.is_dir():
        for f in sorted(stories_dir.glob("*.json")):
            rel = f.resolve().relative_to(root).as_posix()
            try:
                d = json.loads(f.read_text(encoding="utf-8"))
            except Exception:
                continue
            for s in (d if isinstance(d, list) else d.get("stories", [])):
                if isinstance(s, dict) and s.get("id"):
                    out.append(entity(rel, "story", s["id"]))
    port = read("port/map.json") or {}
    for table in ("states", "menus", "commands"):
        for rid in port.get(table, {}):
            out.append(entity("port/map.json", "port-map-row", f"{table}.{rid}"))
    legacy = read("spec/legacy-map.json") or {}
    for area, items in legacy.get("areas", {}).items():
        for item in items:
            if isinstance(item, dict) and item.get("id"):
                out.append(entity("spec/legacy-map.json", "legacy-item", item["id"],
                                  f"{item.get('status')} ({area})"))
    reg = read("docs/research/registry.json") or {}
    for f in reg.get("follow_up", []):
        if isinstance(f, str):
            m = re.match(r"EXP-[A-Za-z0-9-]*", f)
            if m:
                out.append(entity("docs/research/registry.json", "registry-entry", m.group(0)))
    return sorted(out, key=lambda e: (e["path"], e["entity_type"], e["id"]))


# ------------------------------------------------------------------------ the index

def build(root: Path = ROOT) -> dict:
    """The index of the tree at `root`: its symbols and entities, deterministic."""
    root = Path(root).resolve()
    symbols = rust_symbols(root) + py_symbols(root)
    symbols.sort(key=lambda s: (s["id"], s["path"], s["line"]))
    entities = data_entities(root)
    return {
        "$schema": SCHEMA,
        "counts": {"rust_symbols": sum(1 for s in symbols if s["lang"] == "rust"),
                   "python_symbols": sum(1 for s in symbols if s["lang"] == "python"),
                   "rust_files": len({s["path"] for s in symbols if s["lang"] == "rust"}),
                   "python_files": len({s["path"] for s in symbols if s["lang"] == "python"}),
                   "entities": len(entities)},
        "symbols": symbols,
        "entities": entities,
    }


def render(index: dict) -> str:
    return json.dumps(index, indent=1, ensure_ascii=False, sort_keys=False) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="The shared source index (docs/source-refs.md).")
    ap.add_argument("--root", type=Path, default=ROOT, help="another tree (the tests)")
    ap.add_argument("--out", type=Path, help="write the index here (build/ is not committed)")
    ap.add_argument("--json", action="store_true", help="print the index as JSON")
    ap.add_argument("--check-root", type=Path, help="build it twice and say whether the bytes agree")
    args = ap.parse_args(argv)
    if args.check_root:
        first, second = render(build(args.check_root)), render(build(args.check_root))
        print(f"the index of {args.check_root} is {'deterministic' if first == second else 'NOT DETERMINISTIC'} "
              f"({len(first)} bytes)")
        return 0 if first == second else 1
    index = build(args.root)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(render(index), encoding="utf-8")
        print(f"wrote {args.out}")
    if args.json:
        print(render(index))
    if not args.out and not args.json:
        print(json.dumps(index["counts"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
