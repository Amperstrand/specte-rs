"""Contracts: what a test must preserve, extracted mechanically.

The source contract is derived from the Python AST (pytest/unittest). The
target contract is derived from the Robot Framework parsing model. Parity
between the two is the oracle that lets a cheap model be trusted.

Nothing here calls a model. Everything here is checkable by a test.
"""

from __future__ import annotations

import ast
import hashlib
import re
import tempfile
from dataclasses import dataclass, field, asdict
from pathlib import Path

# --------------------------------------------------------------------------- #
# Source side (pytest / unittest)
# --------------------------------------------------------------------------- #

STRUCTURAL_MARKERS = {"skip", "skipif", "skipunless", "xfail", "expectedfailure",
                      "parametrize", "usefixtures", "filterwarnings"}
SKIP_MARKERS = {"skip", "skipif", "skipunless"}
XFAIL_MARKERS = {"xfail", "expectedfailure"}
RAISES_NAMES = {"raises", "assertraises", "warns", "assertwarns"}
FAIL_NAMES = {"fail", "failunless", "failif"}
MOCK_HINTS = {"mock", "monkeypatch", "mocker", "magicmock", "mock_open", "patch", "asyncmock"}
IO_HINTS = {"open", "socket", "subprocess", "requests", "urllib", "httpx", "tmp_path", "tmpdir",
            "capsys", "capfd"}
TRIVIAL_LITERALS = {""}
MAX_LITERAL_LEN = 60
# unittest.TestCase assert methods: number of leading positional args that are values (the
# optional trailing `msg` is prose and must not be treated as an expected value).
UNITTEST_ARITY = {m: 1 for m in (
    "asserttrue", "assertfalse", "assertisnone", "assertisnotnone", "assertis", "assertisnot",
    "assertnotisinstance", "assertisinstance", "assertcallable", "assertnotcallable",
    "asserthasattr", "assertnothasattr")} | {m: 2 for m in (
    "assertequal", "assertnotequal", "assertalmostequal", "assertnotalmostequal", "assertin",
    "assertnotin", "assertgreater", "assertgreater_equal", "assertgreaterequal", "assertless",
    "assertlessequal", "assertless_equal", "assertregex", "assertnotregex", "assertcountequal",
    "assertlistequal", "asserttupleequal", "assertsetequal", "assertdictequal",
    "assertmultilinesequal", "assertsequenceequal")} | {"fail": 0, "failunless": 0, "failif": 0}


@dataclass
class SourceTest:
    name: str
    node: str
    markers: list[str] = field(default_factory=list)
    fixtures: list[str] = field(default_factory=list)
    asserts: int = 0
    raises: int = 0
    expected_literals: list[str] = field(default_factory=list)
    expected_errors: list[str] = field(default_factory=list)
    uses_mocks: bool = False
    is_async: bool = False
    io: bool = False
    parametrized: bool = False
    has_setup: bool = False
    has_teardown: bool = False
    lines: tuple[int, int] = (0, 0)


@dataclass
class SourceContract:
    path: str
    framework: str
    tests: list[SourceTest]
    helpers: list[str]
    difficulty: str
    reasons: list[str]
    imports: list[dict] = field(default_factory=list)  # {module, names, sibling}

    def to_dict(self) -> dict:
        return asdict(self)


def _imports(tree: ast.Module, path: Path) -> list[dict]:
    """Module-level imports; `sibling` marks modules that live next to the test
    file, i.e. the code under test that the Robot suite must still call."""
    out: list[dict] = []
    seen: set[str] = set()

    def add(mod: str, names: list[str]) -> None:
        if mod and mod not in seen:
            seen.add(mod)
            out.append({"module": mod, "names": names, "sibling": _is_sibling(path, mod)})

    for node in tree.body:
        if isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            # the full dotted name: `util.controller` is a package module, not `util.py`
            add(node.module, [a.asname or a.name for a in node.names])
        elif isinstance(node, ast.Import):
            for a in node.names:
                add(a.name, [a.asname or a.name])
    return out


def library_ref(module: str) -> str:
    """How a Robot suite imports a local module: by dotted name when it is a package
    module (`util.controller`), by file name when it sits next to the tests (`utils.py`)."""
    return module if "." in module else f"{module}.py"


def _is_sibling(path: Path, module: str) -> bool:
    base = Path(path).parent
    rel = module.replace(".", "/")
    if (base / f"{rel}.py").exists() or (base / rel).is_dir():
        return True
    # A package module's real siblings sit at the import root (the first ancestor without
    # __init__.py): `src/apps/compatibility.py` importing `helpers` means `src/helpers.py`.
    while (base / "__init__.py").exists():
        base = base.parent
    return (base / f"{rel}.py").exists() or (base / rel).is_dir()


def _dotted(node: ast.AST) -> str:
    """Dotted name for Name/Attribute chains, else ''."""
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if isinstance(node, ast.Name):
        parts.append(node.id)
        return ".".join(reversed(parts))
    return ""


def _last_segment(dotted: str) -> str:
    return dotted.rsplit(".", 1)[-1].lower()


def _markers_of(decos: list[ast.AST]) -> list[str]:
    out: list[str] = []
    for d in decos:
        target = d.func if isinstance(d, ast.Call) else d
        dotted = _dotted(target)
        if not dotted:
            continue
        seg = _last_segment(dotted)
        if "mark" in dotted.lower() or "unittest" in dotted.lower() or seg in (
                SKIP_MARKERS | XFAIL_MARKERS | FAIL_NAMES):
            out.append(seg)
    return out


def _class_kind(cls: ast.ClassDef) -> str:
    """'unittest' | 'pytest' | '' for a class."""
    for base in cls.bases:
        d = _dotted(base).lower()
        if d.endswith("testcase"):
            return "unittest"
    return "pytest" if cls.name.startswith("Test") else ""


def _fixture_names(args: ast.arguments) -> list[str]:
    names = [a.arg for a in args.posonlyargs + args.args + args.kwonlyargs]
    if names and names[0] in ("self", "cls"):
        names = names[1:]
    return names


def _literal(value) -> str | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, str):
        if value in TRIVIAL_LITERALS or len(value) > MAX_LITERAL_LEN:
            return None
        return value
    if isinstance(value, (int, float)):
        return str(value)
    return None


def _scan_asserts(fn: ast.AST, t: SourceTest) -> None:
    """Count assertions and collect expected values inside assert statements."""
    lits: dict[str, None] = {}
    errors: dict[str, None] = {}

    def add_constants(node: ast.AST) -> None:
        for n in ast.walk(node):
            if isinstance(n, ast.Constant):
                v = _literal(n.value)
                if v is not None:
                    lits[v] = None

    for node in ast.walk(fn):
        if isinstance(node, ast.Assert):
            t.asserts += 1
            add_constants(node.test)  # the msg expression is prose, not an expected value
            continue
        if isinstance(node, ast.Call):
            d = _dotted(node.func).lower()
            seg = _last_segment(d)
            if seg in RAISES_NAMES and (d.startswith("pytest.") or seg in ("assertraises", "assertwarns")):
                t.raises += 1
                if node.args:
                    first = node.args[0]
                    name = getattr(first, "id", None) or getattr(first, "attr", None)
                    if name:
                        errors[name] = None
                for kw in node.keywords:
                    if kw.arg == "match" and isinstance(kw.value, ast.Constant):
                        v = _literal(kw.value.value)
                        if v is not None:
                            lits[v] = None
                continue
            if (seg.startswith("assert") and d.startswith("self.")) or seg in FAIL_NAMES:
                t.asserts += 1
                # unittest assert methods take an optional trailing msg: skip it.
                n_value_args = UNITTEST_ARITY.get(seg, len(node.args))
                for a in node.args[:n_value_args]:
                    add_constants(a)
                for kw in node.keywords:
                    if kw.arg != "msg":
                        add_constants(kw.value)

    t.expected_literals = list(lits)
    t.expected_errors = list(errors)


def _scan_features(fn: ast.AST, t: SourceTest) -> None:
    for node in ast.walk(fn):
        if isinstance(node, ast.AsyncFunctionDef):
            t.is_async = True
        if isinstance(node, ast.Name):
            n = node.id.lower()
            if n in MOCK_HINTS or n.startswith("mock"):
                t.uses_mocks = True
            if n in IO_HINTS:
                t.io = True
        if isinstance(node, ast.Attribute):
            a = node.attr.lower()
            if a in MOCK_HINTS or a.startswith("mock") or a == "monkeypatch":
                t.uses_mocks = True
        if isinstance(node, ast.Call):
            d = _dotted(node.func).lower()
            if any(d.startswith(p + ".") for p in ("requests", "httpx", "urllib", "socket", "subprocess")) \
                    or d == "open":
                t.io = True
    if any(f in IO_HINTS for f in t.fixtures):
        t.io = True


def extract_source(path: Path | str, text: str | None = None) -> SourceContract:
    path = Path(path)
    text = text if text is not None else path.read_text(encoding="utf-8", errors="replace")
    tree = ast.parse(text)
    tests: list[SourceTest] = []
    helpers: list[str] = []
    frameworks: set[str] = set()

    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            if not node.name.startswith("test") and not node.name.startswith("Test"):
                helpers.append(node.name)

    def add_fn(fn, cls: str | None, class_markers: list[str], unittest_cls: bool,
               has_setup: bool, has_teardown: bool) -> None:
        if not fn.name.startswith("test"):
            return
        t = SourceTest(
            name=f"{cls}::{fn.name}" if cls else fn.name,
            node=f"{path.name}::{cls}::{fn.name}" if cls else f"{path.name}::{fn.name}",
            markers=list(dict.fromkeys(class_markers + _markers_of(fn.decorator_list))),
            fixtures=_fixture_names(fn.args),
            has_setup=has_setup,
            has_teardown=has_teardown,
            lines=(fn.lineno, getattr(fn, "end_lineno", fn.lineno) or fn.lineno),
        )
        _scan_asserts(fn, t)
        _scan_features(fn, t)
        t.parametrized = "parametrize" in t.markers
        tests.append(t)
        frameworks.add("unittest" if unittest_cls else "pytest")

    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            add_fn(node, None, [], False, False, False)
        elif isinstance(node, ast.ClassDef):
            kind = _class_kind(node)
            class_markers = _markers_of(node.decorator_list)
            has_setup = has_teardown = False
            for item in node.body:
                n = item.name.lower() if hasattr(item, "name") else ""
                if n in ("setup", "setup_method", "setup_class", "setuptestcase"):
                    has_setup = True
                if n in ("teardown", "teardown_method", "teardown_class"):
                    has_teardown = True
            for item in node.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    add_fn(item, node.name, class_markers, kind == "unittest", has_setup, has_teardown)

    reasons: list[str] = []
    for t in tests:
        if t.parametrized:
            reasons.append(f"{t.name}: parametrized")
        if t.uses_mocks:
            reasons.append(f"{t.name}: mocks/monkeypatch")
        if t.is_async:
            reasons.append(f"{t.name}: async")
        if len(t.fixtures) > 2:
            reasons.append(f"{t.name}: {len(t.fixtures)} fixtures")
        if t.io:
            reasons.append(f"{t.name}: I/O")
    framework = "unknown"
    if frameworks == {"pytest", "unittest"}:
        framework = "mixed"
    elif frameworks:
        framework = next(iter(frameworks))
    return SourceContract(
        path=str(path),
        framework=framework,
        tests=tests,
        helpers=helpers,
        difficulty="complex" if reasons else "simple",
        reasons=reasons,
        imports=_imports(tree, path),
    )


def describe_test(t: SourceTest, robot_hints: bool = False) -> str:
    """One line of plain text per test: what must hold in any faithful rewrite of it."""
    bits = [f"assertions={t.asserts}"]
    if t.raises:
        bits.append(f"expected exceptions={t.raises}")
    if t.expected_literals:
        shown = ", ".join(repr(x) for x in t.expected_literals[:12])
        bits.append(f"expected values: {shown}")
    if t.expected_errors:
        bits.append(f"must raise: {', '.join(t.expected_errors)}")
    tags = [m for m in t.markers if m not in STRUCTURAL_MARKERS]
    if tags:
        bits.append(f"tags: {', '.join(tags)}")
    for m in t.markers:
        if m in SKIP_MARKERS:
            bits.append("skipped in source -> tag robot:skip" if robot_hints else "skipped in source")
        if m in XFAIL_MARKERS:
            bits.append("xfail in source -> tags xfail and robot:skip" if robot_hints else "xfail in source")
    if t.fixtures:
        bits.append(f"fixtures/params: {', '.join(t.fixtures)}")
    if t.has_setup:
        bits.append("class has setUp")
    if t.has_teardown:
        bits.append("class has tearDown")
    return f"- {t.node} [{t.lines[0]}-{t.lines[1]}]: " + "; ".join(bits)


def describe_source(c: SourceContract, library_hint: bool = True) -> str:
    lines = [f"Source file: {Path(c.path).name} (framework: {c.framework}; {len(c.tests)} tests)"]
    for t in c.tests:
        lines.append(describe_test(t, robot_hints=library_hint))
    if c.helpers:
        lines.append("Non-test helpers defined in the source module: " + ", ".join(c.helpers))
    for imp in c.imports:
        if imp["sibling"] and library_hint:
            lines.append(f"Imports from local module '{imp['module']}': {', '.join(imp['names'])} "
                         f"(call these through `Library    {library_ref(imp['module'])}`; never "
                         f"re-implement them as Robot keywords)")
    return "\n".join(lines)


# --------------------------------------------------------------------------- #
# Target side (Robot Framework)
# --------------------------------------------------------------------------- #

ASSERTION_RE = re.compile(r"should|expect|^fail$|passexecution")
SKIP_TAGS = {"robot:skip", "robot:skip-on", "robot:skip-if"}
SKIP_TAGS_N = {re.sub(r"[^a-z0-9]", "", t) for t in SKIP_TAGS}


@dataclass
class RobotTest:
    name: str
    tags: list[str] = field(default_factory=list)
    asserts: int = 0
    keywords: list[str] = field(default_factory=list)
    args: list[str] = field(default_factory=list)
    text: str = ""
    has_setup: bool = False
    has_teardown: bool = False
    template: str | None = None


@dataclass
class RobotContract:
    path: str
    tests: list[RobotTest]
    default_tags: list[str] = field(default_factory=list)
    force_tags: list[str] = field(default_factory=list)
    test_setup: str | None = None
    test_teardown: str | None = None
    libraries: list[str] = field(default_factory=list)
    resources: list[str] = field(default_factory=list)
    user_keywords: dict[str, int] = field(default_factory=dict)  # name -> assertions in body
    calls: list[str] = field(default_factory=list)  # every keyword call, tests and user keywords
    error: str | None = None


def _val(x):
    """Token -> str; pass strings through."""
    return x.value if hasattr(x, "value") else (x or "")


def _norm_kw(name: str) -> str:
    return re.sub(r"[ _]", "", name).lower()


def _walk(stmts):
    for st in stmts:
        yield st
        # Blocks keep nested statements in `body`; IF/TRY keep ELSE/ELSE IF chains in `orelse`
        # (a nested block in RF 7, a list in older versions).
        for attr in ("body", "orelse"):
            body = getattr(st, attr, None)
            if isinstance(body, (list, tuple)):
                yield from _walk(body)
            elif body is not None and hasattr(body, "body"):
                yield from _walk([body])


def _call_parts(kc) -> tuple[str, list[str]]:
    """Return (keyword name, args), handling `AND` continuation lines."""
    kw = _val(kc.keyword) if kc.keyword is not None else ""
    args = [_val(a) for a in kc.args]
    if kw.upper() == "AND" and args:
        kw, args = args[0], args[1:]
    return kw, args


def _count_assertions(body, user_kw: dict[str, int], asserting_re) -> tuple[int, list[str], list[str], str]:
    asserts = 0
    names: list[str] = []
    args_all: list[str] = []
    texts: list[str] = []
    for st in _walk(body):
        if type(st).__name__ != "KeywordCall":
            continue
        kw, args = _call_parts(st)
        if not kw:
            continue
        names.append(kw)
        args_all.extend(args)
        texts.append(" ".join([kw] + args))
        nk = _norm_kw(kw)
        if ASSERTION_RE.search(nk) or asserting_re.search(nk):
            asserts += 1
        elif kw in user_kw:
            asserts += user_kw[kw]
    return asserts, names, args_all, "\n".join(texts)


def parse_robot(text: str, path: str = "<candidate>", asserting_keywords: str = "^$") -> RobotContract:
    """Parse Robot text into a contract. Never raises; sets `.error` on failure."""
    from robot.api import get_model
    from robot.parsing.model import statements as st
    from robot.parsing.model.blocks import Keyword, TestCase

    asserting_re = re.compile(asserting_keywords)
    with tempfile.NamedTemporaryFile("w", suffix=".robot", delete=False, encoding="utf-8") as f:
        f.write(text)
        tmp = f.name
    try:
        model = get_model(tmp)
    except Exception as e:  # DataError and friends
        return RobotContract(path=path, tests=[], error=str(e).strip())
    finally:
        Path(tmp).unlink(missing_ok=True)

    c = RobotContract(path=path, tests=[])
    # Pass 1: settings and user keywords (they may be defined after the tests in the file).
    for section in model.sections:
        body = getattr(section, "body", None) or []
        for s in body:
            if isinstance(s, st.LibraryImport):
                c.libraries.append(_val(s.name))
            elif isinstance(s, st.ResourceImport):
                c.resources.append(_val(s.name))
            elif isinstance(s, st.DefaultTags):
                c.default_tags = list(s.values)
            elif isinstance(s, st.TestTags):   # `Test Tags` (RF 7) and legacy `Force Tags`
                c.force_tags = list(s.values)
            elif isinstance(s, st.TestSetup):
                c.test_setup = s.name
            elif isinstance(s, st.TestTeardown):
                c.test_teardown = s.name
            elif isinstance(s, Keyword):
                a, _, _, txt = _count_assertions(s.body, c.user_keywords, asserting_re)
                c.user_keywords[_val(s.name)] = a
                c.calls.extend(x for x in txt.split("\n") if x)
    # Pass 2: test cases.
    for section in model.sections:
        body = getattr(section, "body", None) or []
        for s in _walk(body):
            if isinstance(s, TestCase):
                a, names, args, txt = _count_assertions(s.body, c.user_keywords, asserting_re)
                rt = RobotTest(name=_val(s.name), asserts=a, keywords=names, args=args, text=txt)
                for inner in _walk(s.body):
                    if isinstance(inner, st.Tags):
                        rt.tags.extend(inner.values)
                    elif isinstance(inner, st.Setup):
                        rt.has_setup = True
                    elif isinstance(inner, st.Teardown):
                        rt.has_teardown = True
                    elif isinstance(inner, st.Template):
                        rt.template = inner.value
                c.tests.append(rt)
                c.calls.extend(x for x in txt.split("\n") if x)
    return c


# --------------------------------------------------------------------------- #
# Parity
# --------------------------------------------------------------------------- #

@dataclass
class Violation:
    code: str
    message: str
    test: str | None = None
    severity: str = "error"

    def line(self) -> str:
        return f"[{self.severity}] {self.code}: {self.message}"


def _norm_name(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower())


_VAR_SPACE = re.compile(r"\$\{SPACE(?:\s*\*\s*(\d+))?\s*\}", re.IGNORECASE)
_VAR_EMPTY = re.compile(r"\$\{EMPTY(?:\s*\*\s*\d+)?\s*\}", re.IGNORECASE)
_VAR_LITERAL = re.compile(r"\$\{(-?\d+(?:\.\d+)?|None|True|False)\}")


def expand_robot_value(arg: str) -> str:
    """Approximate the runtime string of a Robot argument so an expected literal
    from the source can be found in it: `${SPACE}`, `${SPACE * 2}`, `${EMPTY}`,
    `${5}`, `${1.5}`, quoted strings and backslash escapes."""
    s = _VAR_SPACE.sub(lambda m: " " * int(m.group(1) or 1), arg)
    s = _VAR_EMPTY.sub("", s)
    s = _VAR_LITERAL.sub(r"\1", s)
    if len(s) >= 2 and s[0] == '"' and s[-1] == '"':
        s = s[1:-1]
    s = s.replace("\\ ", " ").replace("\\t", "\t").replace("\\n", "\n")
    return s.replace("\\\\", "\\")


def _literal_present(lit: str, rt: RobotTest) -> bool:
    if lit in rt.text:
        return True
    return any(lit in expand_robot_value(a) for a in rt.args)


def expected_target_name(src_name: str, transform: str) -> str:
    """Normalized name a Robot test case must carry for a source test."""
    base = src_name.split("::")[-1]
    if transform == "title":
        base = re.sub(r"^test_", "", base)
    return _norm_name(base)


def _target_name_keys(rt_name: str) -> set[str]:
    n = rt_name
    keys = {_norm_name(n)}
    stripped = re.sub(r"^test[\s_\-]+", "", n, flags=re.I)
    keys.add(_norm_name(stripped))
    return keys


def _legacy_test_module(src: SourceContract) -> str:
    """Module name of the file being migrated, taken from a node id (`.../test_x.py::T::test_a`)."""
    for t in src.tests:
        head = (t.node or "").split("::")[0]
        if head.endswith(".py"):
            return Path(head).stem
    return ""


def check_parity(src: SourceContract, tgt: RobotContract, name_transform: str = "title",
                 allow_extra_tests: bool = False) -> list[Violation]:
    v: list[Violation] = []
    if tgt.error:
        v.append(Violation("robot_parse", f"Robot file does not parse: {tgt.error[:300]}"))
        return v
    if not src.tests:
        v.append(Violation("no_source_tests", "source file has no tests; nothing to migrate", severity="warning"))
        return v
    if not tgt.tests:
        v.append(Violation("no_target_tests", "Robot file has no test cases in *** Test Cases ***"))
        return v

    by_key: dict[str, list[RobotTest]] = {}
    for rt in tgt.tests:
        for k in _target_name_keys(rt.name):
            by_key.setdefault(k, []).append(rt)

    matched: set[int] = set()
    for t in src.tests:
        key = expected_target_name(t.name, name_transform)
        cands = by_key.get(key, [])
        if not cands:
            v.append(Violation("missing_test",
                               f"test '{t.node}' from the source has no test case in the Robot file "
                               f"(expected a test case named after '{t.name.split('::')[-1]}')", t.node))
            continue
        rt = cands[0]
        matched.add(id(rt))
        if rt.asserts < t.asserts:
            v.append(Violation("weakened_asserts",
                               f"test case '{rt.name}' has {rt.asserts} assertion keyword(s) but the source "
                               f"'{t.node}' has {t.asserts}; every assertion must be kept (Should Be Equal, "
                               f"Should Be True, Should Contain, Run Keyword And Expect Error, ...)", t.node))
        for lit in t.expected_literals:
            if not _literal_present(lit, rt):
                v.append(Violation("missing_literal",
                                   f"test case '{rt.name}' is missing expected value {lit!r} from the source "
                                   f"assertions in '{t.node}'", t.node))
        for err in t.expected_errors:
            if err.lower() not in rt.text.lower():
                v.append(Violation("missing_error_type",
                                   f"test case '{rt.name}' must expect the error '{err}' raised in '{t.node}' "
                                   f"(use Run Keyword And Expect Error with a pattern containing it)", t.node))
        tags_norm = {_norm_name(x) for x in rt.tags + tgt.default_tags + tgt.force_tags}
        for m in t.markers:
            if m in STRUCTURAL_MARKERS:
                continue
            if _norm_name(m) not in tags_norm:
                v.append(Violation("missing_tag",
                                   f"test case '{rt.name}' is missing tag '{m}' (marker on '{t.node}')", t.node))
        if any(m in SKIP_MARKERS for m in t.markers) and not (tags_norm & SKIP_TAGS_N):
            v.append(Violation("skip_not_preserved",
                               f"source test '{t.node}' is skipped; test case '{rt.name}' must carry the tag "
                               f"'robot:skip'", t.node))
        if any(m in XFAIL_MARKERS for m in t.markers) and "xfail" not in tags_norm:
            v.append(Violation("xfail_not_preserved",
                               f"source test '{t.node}' is xfail; tag test case '{rt.name}' with 'xfail' "
                               f"and 'robot:skip'", t.node))
        if t.has_setup and not (rt.has_setup or tgt.test_setup):
            v.append(Violation("setup_dropped",
                               f"source '{t.node}' has a class setUp; add [Setup] or Test Setup to "
                               f"'{rt.name}'", t.node, severity="warning"))
        if t.has_teardown and not (rt.has_teardown or tgt.test_teardown):
            v.append(Violation("teardown_dropped",
                               f"source '{t.node}' has a class tearDown; add [Teardown] or Test Teardown to "
                               f"'{rt.name}'", t.node, severity="warning"))

    # The suite must still exercise the code under test: a local import in the
    # source needs a Library/Resource import in the suite, and nothing in the
    # suite may re-implement an imported function as a Robot keyword.
    sibling = [i for i in src.imports if i.get("sibling")]
    if sibling:
        mods = ", ".join(i["module"] for i in sibling)
        if not (tgt.libraries or tgt.resources):
            v.append(Violation("no_library_import",
                               f"the source imports local module(s) {mods} but the Robot file has no Library "
                               f"or Resource import, so it does not test the real code "
                               f"(add `Library    {library_ref(sibling[0]['module'])}` in *** Settings ***)"))
        else:
            for imp in sibling:
                mn = _norm_name(imp["module"])
                if not any(mn in _norm_name(x) for x in tgt.libraries + tgt.resources):
                    v.append(Violation("library_not_referenced",
                                       f"the source imports '{imp['module']}' but no Library or Resource "
                                       f"in the Robot file refers to it", severity="warning"))
        imported = {(_norm_name(n), imp["module"]) for imp in sibling for n in imp["names"]}
        by_name: dict[str, str] = {}
        for n, m in imported:
            by_name.setdefault(n, m)
        for kw_name in tgt.user_keywords:
            if _norm_kw(kw_name) in by_name:
                v.append(Violation("reimplemented_symbol",
                                   f"user keyword '{kw_name}' re-implements the function imported from "
                                   f"'{by_name[_norm_kw(kw_name)]}'; delete the keyword and call the library "
                                   f"function instead, otherwise the test checks its own copy"))

    # Nothing in the suite may call the file being migrated. With a behavioural gate the
    # cheapest way to green is to run the legacy test from Robot, and the source directory
    # is on the target's import path, so that module resolves (measured on specter-diy: a
    # suite of 13 `Call Method` lines over the legacy test class passed 12 of 13 tests).
    legacy = _legacy_test_module(src)
    if legacy:
        pat = re.compile(rf"(?<![A-Za-z0-9_]){re.escape(legacy)}(?![A-Za-z0-9_])")
        if any(pat.search(x) for x in tgt.libraries + tgt.resources + tgt.calls):
            v.append(Violation("calls_legacy_test",
                               f"the suite refers to '{legacy}', the file being migrated: write every test "
                               f"in Robot; importing that file or calling its test classes runs the legacy "
                               f"test instead of migrating it"))

    if not allow_extra_tests:
        for rt in tgt.tests:
            if id(rt) not in matched:
                v.append(Violation("extra_test",
                                   f"test case '{rt.name}' does not correspond to any source test; "
                                   f"do not add tests", rt.name))
    return v


def sha8(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", "replace")).hexdigest()[:8]
