"""Target contract for a Rust port: the items a candidate file defines, and the parity
rules against the Python module and tests it has to mirror. Nothing here calls a model.

The scanner is deliberately small (no syn, no tree-sitter): strings, chars and comments
are blanked out, then items are found by keyword at the brace depth of their block.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .contracts import Violation

_WORD = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_ITEM_WORDS = {"fn", "struct", "enum", "trait", "type", "mod", "impl", "static", "use", "macro_rules"}
_MODIFIERS = {"pub", "async", "unsafe", "extern", "default", "crate"}
_STR_START = re.compile(r'(?:(?:b?r|rb)#*|b)?"')
_CHAR = re.compile(r"'(?:\\u\{[0-9a-fA-F]+\}|\\.|[^'\\])'")
_ASSERT_RE = re.compile(r"\b(?:debug_)?assert(?:_eq|_ne)?!")
_OMIT_RE = re.compile(r"//\s*rw-omit:\s*([A-Za-z_][A-Za-z0-9_]*)\s*:?\s*(.*)")
_TEST_ATTR = re.compile(r"#\[\s*(?:\w+::)?test\b")
_IDENT_AFTER = re.compile(r"\s*([A-Za-z_][A-Za-z0-9_]*)")
_INT_TYPES = {"u8", "u16", "u32", "u64", "u128", "usize", "i8", "i16", "i32", "i64", "i128", "isize"}


@dataclass
class RustFn:
    name: str
    path: list[str] | None  # enclosing modules; None inside an impl block (a method)
    params: str
    ret: str
    is_pub: bool
    is_test: bool
    is_ignore: bool
    attrs: list[str]
    asserts: int
    lines: tuple[int, int]
    generic: bool = False
    in_tests: bool = False  # defined inside a `#[cfg(test)] mod`: a test helper, not a port

    @property
    def is_method(self) -> bool:
        return self.path is None

    def param_list(self) -> list[str]:
        return split_top_level(self.params, ",")


@dataclass
class RustContract:
    path: str = "<candidate>"
    fns: list[RustFn] = field(default_factory=list)
    tests: list[str] = field(default_factory=list)
    ignored_tests: list[str] = field(default_factory=list)
    consts: list[tuple[str, str]] = field(default_factory=list)
    types: list[tuple[str, str]] = field(default_factory=list)  # (kind, name)
    variants: list[str] = field(default_factory=list)
    uses: list[str] = field(default_factory=list)
    deps: list[str] = field(default_factory=list)
    omits: dict[str, str] = field(default_factory=dict)
    error: str | None = None


# --------------------------------------------------------------------------- #
# Lexing helpers
# --------------------------------------------------------------------------- #

def blank_noncode(text: str) -> str:
    """The text with comments, string literals and char literals replaced by spaces. Newlines
    are kept so brace depth and line numbers stay valid."""
    out = list(text)
    n = len(text)

    def wipe(a: int, b: int) -> None:
        for k in range(a, min(b, n)):
            if text[k] != "\n":
                out[k] = " "

    i = 0
    while i < n:
        c = text[i]
        if text.startswith("//", i):
            j = text.find("\n", i)
            j = n if j < 0 else j
            wipe(i, j)
            i = j
            continue
        if text.startswith("/*", i):
            j = text.find("*/", i + 2)
            j = n if j < 0 else j + 2
            wipe(i, j)
            i = j
            continue
        token_start = i == 0 or not (text[i - 1].isalnum() or text[i - 1] in "_#")
        m = _STR_START.match(text, i) if token_start else None
        if m:
            if "r" in m.group(0):
                # raw string: closed by '"' plus the same number of '#'
                hashes = m.group(0).count("#")
                close = '"' + "#" * hashes
                j = text.find(close, m.end())
                j = n if j < 0 else j + len(close)
            else:
                j = m.end()
                while j < n and text[j] != '"':
                    j += 2 if text[j] == "\\" else 1
                j = min(j + 1, n)
            wipe(i, j)
            i = j
            continue
        if c == "'":
            m = _CHAR.match(text, i)
            if m:
                wipe(i, m.end())
                i = m.end()
                continue
        i += 1
    return "".join(out)


def split_top_level(text: str, sep: str = ",") -> list[str]:
    """Split on `sep` that is not nested in (), [], {} or <>."""
    parts, depth, cur = [], 0, []
    pair = {"(": ")", "[": "]", "{": "}", "<": ">"}
    for ch in text:
        if ch in pair:
            depth += 1
        elif ch in ")]}>":
            depth -= 1
        if ch == sep and depth == 0:
            parts.append("".join(cur))
            cur = []
        else:
            cur.append(ch)
    parts.append("".join(cur))
    return [p.strip() for p in parts if p.strip()]


def _line_of(text: str, pos: int) -> int:
    return text.count("\n", 0, pos) + 1


def _prev_nonspace(text: str, i: int, start: int) -> str | None:
    j = i - 1
    while j >= start:
        if not text[j].isspace():
            return text[j]
        j -= 1
    return None


def _matching(text: str, open_pos: int, open_ch: str, close_ch: str) -> int:
    depth = 0
    for j in range(open_pos, len(text)):
        if text[j] == open_ch:
            depth += 1
        elif text[j] == close_ch:
            depth -= 1
            if depth == 0:
                return j
    return len(text) - 1


def _item_span(blanked: str, start: int, limit: int) -> tuple[int | None, int]:
    """(position of the body '{' or None for a ';' declaration, position after the item)."""
    depth, i = 0, start
    while i < limit:
        c = blanked[i]
        if c in "([":
            depth += 1
        elif c in ")]":
            depth -= 1
        elif c == "{" and depth == 0:
            return i, min(_matching(blanked, i, "{", "}") + 1, limit)
        elif c == ";" and depth == 0:
            return None, i + 1
        i += 1
    return None, limit


def _is_modifier(blanked: str, end: int, word: str) -> bool:
    """`const` is a modifier in `const fn`; `pub` always is."""
    if word == "pub":
        return True
    j = end
    while True:
        m = re.compile(r"\s*([A-Za-z_][A-Za-z0-9_]*)").match(blanked, j)
        if not m:
            return False
        if m.group(1) in ("unsafe", "extern", "async"):
            j = m.end()
            continue
        return m.group(1) == "fn"


def _item_name(word: str, header: str) -> str:
    if word == "impl":
        m = re.search(r"\bfor\b", header)
        if m:
            t = _IDENT_AFTER.match(header, m.end())
            return t.group(1) if t else "?"
        m = re.search(r"\bimpl\b\s*(?:<.*?>\s*)?([A-Za-z_][A-Za-z0-9_:]*)", header, re.S)
        return m.group(1).split("::")[-1] if m else "?"
    m = _IDENT_AFTER.match(header, len(word))
    return m.group(1) if m else "?"


def _signature(header: str) -> tuple[str, str, bool]:
    """(params text, return type text, has type generics) for a fn header. A lifetime-only
    `<\'a>` is not a generic: the function can still be called with plain arguments."""
    name_m = _IDENT_AFTER.match(header, 2)
    rest = header[name_m.end():] if name_m else header
    generic, start = False, 0
    stripped = rest.lstrip()
    if stripped.startswith("<"):
        depth, cur, params = 0, [], []
        for i, ch in enumerate(stripped):
            if ch == "<":
                depth += 1
                if depth == 1:
                    continue
            elif ch == ">":
                depth -= 1
                if depth == 0:
                    start = len(rest) - len(stripped) + i + 1
                    break
            elif ch == "," and depth == 1:
                params.append("".join(cur))
                cur = []
                continue
            cur.append(ch)
        params.append("".join(cur))
        generic = any(p.strip() and not p.strip().startswith("'") for p in params)
    p = rest.find("(", start)
    if p < 0:
        return "", "", generic
    close = _matching(rest, p, "(", ")")
    params = rest[p + 1:close]
    after = rest[close + 1:]
    ret = ""
    if "->" in after:
        ret = after.split("->", 1)[1]
        ret = re.split(r"\bwhere\b", ret, maxsplit=1)[0]
    return params.strip(), ret.strip(), generic


def _enum_variants(body: str) -> list[str]:
    """Identifiers at depth 0 of an enum body (blanked text)."""
    variants, depth, i = [], 0, 0
    while i < len(body):
        c = body[i]
        if c in "([{":
            depth += 1
        elif c in ")]}":
            depth -= 1
        elif depth == 0:
            prev = _prev_nonspace(body, i, 0)
            if not (prev and (prev.isalnum() or prev in "_#")):
                m = _WORD.match(body, i)
                if m:
                    variants.append(m.group(0))
                    i = m.end()
                    continue
        i += 1
    return variants


def _use_deps(header: str) -> list[str]:
    """First path segment of every tree in a `use` statement (crate, self and super dropped)."""
    body = re.sub(r"^\s*use\s+", "", header.strip())
    body = body.rstrip(";").strip()
    deps: list[str] = []

    def walk(part: str) -> None:
        part = part.strip()
        if not part:
            return
        if part.startswith("{"):
            for inner in split_top_level(part[1:-1]):
                walk(inner)
            return
        m = _WORD.match(part)
        if m:
            deps.append(m.group(0))

    for part in split_top_level(body):
        walk(part)
    return sorted({d for d in deps if d not in ("crate", "self", "super")})


# --------------------------------------------------------------------------- #
# Scanner
# --------------------------------------------------------------------------- #

def _scan(blanked: str, original: str, start: int, end: int, path: list[str] | None, c: RustContract,
          test_ctx: bool = False) -> None:
    depth, i = 0, start
    attrs: list[str] = []
    is_pub = False
    while i < end:
        ch = blanked[i]
        if ch in "{([":
            depth += 1
            i += 1
            continue
        if ch in "})]":
            depth -= 1
            i += 1
            continue
        if depth != 0:
            i += 1
            continue
        # A word is part of a longer identifier only when the character right before it is
        # alphanumeric; whitespace is a token boundary (`extern "C" fn`, `pub const X`).
        if i > start and (blanked[i - 1].isalnum() or blanked[i - 1] == "_"):
            i += 1
            continue
        if ch == "#":
            j = i + 1
            if j < end and blanked[j] == "!":
                j += 1
            if j < end and blanked[j] == "[":
                k = _matching(blanked, j, "[", "]")
                attrs.append(original[i:k + 1].strip())
                i = k + 1
                continue
            i += 1
            continue
        m = _WORD.match(blanked, i)
        if not m:
            i += 1
            continue
        word = m.group(0)
        if word == "pub" or (word == "const" and _is_modifier(blanked, m.end(), word)) or \
                word in _MODIFIERS:
            if word == "pub":
                is_pub = True
            i = m.end()
            continue
        if word in _ITEM_WORDS or word == "const":  # a `const` that is not the `const fn` modifier
            open_pos, stop = _item_span(blanked, i, end)
            header = blanked[i: open_pos if open_pos is not None else stop]
            name = _item_name(word, header)
            line0, line1 = _line_of(original, i), _line_of(original, max(stop - 1, i))
            is_test = any(_TEST_ATTR.search(a) for a in attrs)
            is_ignore = any("ignore" in a for a in attrs)
            if word == "fn":
                params, ret, generic = _signature(header)
                body = blanked[open_pos + 1: stop - 1] if open_pos is not None else ""
                c.fns.append(RustFn(name, path, params, ret, is_pub, is_test, is_ignore, list(attrs),
                                    len(_ASSERT_RE.findall(body)), (line0, line1), generic, test_ctx))
                if is_test:
                    (c.ignored_tests if is_ignore else c.tests).append(name)
            elif word == "mod":
                if open_pos is not None:
                    is_test_mod = test_ctx or any("test" in a for a in attrs)
                    _scan(blanked, original, open_pos + 1, stop - 1, (path or []) + [name], c, is_test_mod)
                c.types.append(("mod", name))
            elif word == "impl":
                if open_pos is not None:
                    _scan(blanked, original, open_pos + 1, stop - 1, None, c)
                c.types.append(("impl", name))
            else:
                if word == "enum" and open_pos is not None:
                    c.variants.extend(_enum_variants(blanked[open_pos + 1: stop - 1]))
                if word in ("const", "static"):
                    c.consts.append((name, header.split("=", 1)[1].strip()[:80] if "=" in header else ""))
                elif word == "use":
                    c.uses.append(re.sub(r"\s+", " ", header.strip()))
                else:
                    c.types.append((word, name))
            i = stop
            attrs, is_pub = [], False
            continue
        i = m.end()


def parse_rust(text: str, path: str = "<candidate>") -> RustContract:
    """Parse Rust text into a contract. Never raises."""
    c = RustContract(path=path)
    try:
        blanked = blank_noncode(text)
        _scan(blanked, text, 0, len(blanked), [], c)
        c.deps = sorted({d for u in c.uses for d in _use_deps(u)})
        for name, reason in _OMIT_RE.findall(text):
            c.omits[name] = reason.strip()[:200]
        if not c.fns:
            c.error = "no `fn` found in the Rust file"
    except Exception as e:  # a scanner bug must surface as a contract error, not a lost run
        c.error = f"scanner failed: {type(e).__name__}: {e}"
    return c


# --------------------------------------------------------------------------- #
# Parity
# --------------------------------------------------------------------------- #

def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower())


def _camel(s: str) -> str:
    return "".join(p[:1].upper() + p[1:] for p in re.split(r"[_\s]+", s.strip()) if p)


def _quote_free(text: str) -> str:
    """Rust writes byte and string literals with double quotes, Python repr with single ones."""
    return text.replace("'", '"')


def check_port_parity(port, rust: RustContract, rust_text: str = "") -> list[Violation]:
    """`port` is a PortContract: `.module` (ModuleContract) and `.tests` [(rel, SourceContract)]."""
    v: list[Violation] = []
    mod = port.module
    if rust.error:
        v.append(Violation("rust_parse", f"Rust file does not parse: {rust.error[:300]}"))
        return v
    fns = {_norm(f.name): f for f in rust.fns if not f.is_test and not f.in_tests}
    tests = {_norm(f.name): f for f in rust.fns if f.is_test}
    type_names = {_norm(n) for _, n in rust.types} | {_norm(x) for x in rust.variants}
    const_names = {_norm(n) for n, _ in rust.consts}
    omitted = {_norm(k): reason for k, reason in rust.omits.items()}

    for f in mod.functions:
        k = _norm(f.name)
        if k in fns:
            if fns[k].is_method:
                v.append(Violation("fn_is_method", f"function '{f.name}' is ported as a method inside an impl "
                                                       f"block; port it as a free function `fn {f.name}`"))
            continue
        if k in omitted:
            v.append(Violation("omitted_fn", f"function '{f.name}' is not ported: {omitted[k]}",
                               f.name, severity="warning"))
            continue
        v.append(Violation("missing_fn", f"function '{f.name}' from the source module has no `fn {f.name}` in "
                                          f"the Rust file (same name, snake_case)", f.name))
    for cls in mod.classes:
        k = _norm(cls.name)
        if k in type_names:
            continue
        if k in omitted:
            v.append(Violation("omitted_class", f"class '{cls.name}' is not ported: {omitted[k]}",
                               cls.name, severity="warning"))
            continue
        v.append(Violation("missing_class", f"class '{cls.name}' has no `struct {_camel(cls.name)}`, "
                                             f"`enum {_camel(cls.name)}` or enum variant in the Rust file", cls.name))
    for cst in mod.constants:
        k = _norm(cst.name)
        if k in const_names:
            continue
        if k in omitted:
            v.append(Violation("omitted_constant", f"constant '{cst.name}' is not ported: {omitted[k]}",
                               cst.name, severity="warning"))
            continue
        v.append(Violation("missing_constant" if cst.literal else "missing_constant_review",
                           f"constant '{cst.name}' = {cst.value} from the source module has no "
                           f"`const {cst.name.upper()}` or `static {cst.name.upper()}` in the Rust file",
                           cst.name, severity="error" if cst.literal else "warning"))

    free_text = _quote_free(rust_text)
    for tf in port.tests:
        tc = tf.contract
        for t in tc.tests:
            base = _norm(t.name.split("::")[-1])
            short = t.name.split("::")[-1]
            if base in tests:
                rf = tests[base]
                if any(m in ("skip", "skipif", "skipunless") for m in t.markers) and not rf.is_ignore:
                    v.append(Violation("skip_not_preserved", f"source test '{t.node}' is skipped; mark the Rust "
                                                             f"test with `#[ignore]`", t.node))
                if rf.asserts < t.asserts:
                    v.append(Violation("fewer_asserts", f"test '{rf.name}' has {rf.asserts} assert macro(s) in "
                                                        f"Rust but the source '{t.node}' has {t.asserts}; check "
                                                        f"that no check was dropped", t.node, severity="warning"))
                continue
            if base in omitted:
                v.append(Violation("omitted_test", f"test '{t.node}' is not ported: {omitted[base]}",
                                   t.node, severity="warning"))
                continue
            v.append(Violation("missing_test", f"test '{t.node}' has no `#[test] fn {short}` in the Rust file. "
                                                f"Port it with the same inputs and expected values, or declare "
                                                f"`// rw-omit: {short}: <reason>` at the top of the file", t.node))
        for t in tc.tests:
            missing = [lit for lit in t.expected_literals if lit not in free_text]
            for lit in missing[:3]:
                v.append(Violation("missing_literal", f"expected value {lit!r} from test '{t.node}' does not "
                                                      f"appear anywhere in the Rust file (verify)", t.node,
                                   severity="warning"))
    return v
